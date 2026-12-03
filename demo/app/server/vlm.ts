import { spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import readline from "node:readline";
import {
  ARC_VLM_PYTHON,
  ARC_VLM_SERVER_SCRIPT,
  REPO_ROOT,
} from "./config.js";
import { mergeVlmSideResults } from "./model.js";
import type { ModelPrediction, VlmSidePrediction } from "./types.js";

export type VlmModelState = "cold" | "loading" | "ready" | "error";

export type VlmPredictionRecord = ModelPrediction & { event_id: string };

interface VlmClipResponse {
  event_id: string;
  side?: "left" | "right" | null;
  arc: boolean | null;
  label: string;
  confidence: number | null;
  when: string | null;
  evidence: string | null;
  model_version: string;
  analyzed_at: string | null;
  signal?: VlmSidePrediction["signal"];
  review?: VlmSidePrediction["review"];
  error?: string;
}

interface PendingReq {
  resolve: (rec: VlmClipResponse) => void;
  reject: (err: Error) => void;
}

/**
 * Manages a single long-lived MiniCPM-V worker process. The model is loaded once
 * and kept resident in GPU memory. Each worker request analyzes one clip only;
 * left and right are separate inferences merged by analyzeEvent().
 */
class VlmManager {
  private child: ChildProcess | null = null;
  private rl: readline.Interface | null = null;
  state: VlmModelState = "cold";
  error: string | null = null;
  private nextId = 1;
  private pending = new Map<number, PendingReq>();
  private readyWaiters: Array<() => void> = [];
  private readyRejectWaiters: Array<(err: Error) => void> = [];
  private stderrTail = "";
  private cleanupRegistered = false;

  isAvailable(): boolean {
    return fs.existsSync(ARC_VLM_PYTHON) && fs.existsSync(ARC_VLM_SERVER_SCRIPT);
  }

  shutdown(): void {
    if (this.child) {
      try {
        this.child.kill("SIGKILL");
      } catch {
        /* ignore */
      }
      this.child = null;
    }
  }

  private registerCleanup(): void {
    if (this.cleanupRegistered) return;
    this.cleanupRegistered = true;
    process.once("exit", () => this.shutdown());
    for (const sig of ["SIGINT", "SIGTERM", "SIGHUP"] as const) {
      process.once(sig, () => {
        this.shutdown();
        process.exit(sig === "SIGINT" ? 130 : 143);
      });
    }
  }

  status() {
    return {
      modelState: this.state,
      modelError: this.error,
      pending: this.pending.size,
    };
  }

  private ensureStarted(): void {
    if (this.child) return;
    this.registerCleanup();
    this.state = "loading";
    this.error = null;
    const offline =
      process.env.ARC_VLM_OFFLINE === "1" || process.env.HF_HUB_OFFLINE === "1";
    const child = spawn(ARC_VLM_PYTHON, [ARC_VLM_SERVER_SCRIPT], {
      cwd: REPO_ROOT,
      env: {
        ...process.env,
        ...(offline ? { HF_HUB_OFFLINE: "1" } : {}),
        PYTORCH_CUDA_ALLOC_CONF: "expandable_segments:True",
      },
    });
    this.child = child;

    const rl = readline.createInterface({ input: child.stdout! });
    this.rl = rl;
    rl.on("line", (line) => this.onLine(line));

    child.stderr?.on("data", (d) => {
      const text = d.toString();
      this.stderrTail = (this.stderrTail + text).slice(-1000);
      process.stderr.write(`[vlm] ${text}`);
    });

    child.on("exit", (code) => {
      const err = new Error(
        `VLM worker exited (code ${code}). ${this.stderrTail.trim().slice(-300)}`,
      );
      for (const [, p] of this.pending) {
        try {
          p.reject(err);
        } catch {
          /* route must catch; never take down API */
        }
      }
      this.pending.clear();
      for (const rej of this.readyRejectWaiters) {
        try {
          rej(err);
        } catch {
          /* ignore */
        }
      }
      this.readyWaiters = [];
      this.readyRejectWaiters = [];
      this.child = null;
      this.rl = null;
      if (this.state === "loading") {
        this.state = "error";
        this.error = err.message;
      } else {
        this.state = "cold";
      }
    });

    child.on("error", (e) => {
      this.state = "error";
      this.error = String(e);
    });
  }

  private onLine(line: string): void {
    const trimmed = line.trim();
    if (!trimmed) return;
    let msg: Record<string, unknown>;
    try {
      msg = JSON.parse(trimmed);
    } catch {
      return;
    }
    if (msg.event === "ready") {
      this.state = "ready";
      for (const w of this.readyWaiters) w();
      this.readyWaiters = [];
      return;
    }
    if (msg.event === "error") {
      this.state = "error";
      this.error = String(msg.error ?? "model load failed");
      return;
    }
    if (typeof msg.id === "number") {
      const p = this.pending.get(msg.id);
      if (!p) return;
      this.pending.delete(msg.id);
      if (msg.error) {
        p.reject(new Error(String(msg.error)));
      } else {
        const { id: _id, ...rest } = msg;
        p.resolve(rest as unknown as VlmClipResponse);
      }
    }
  }

  private async waitUntilReady(reqId: number): Promise<void> {
    if (this.state === "error") {
      this.pending.delete(reqId);
      throw new Error(this.error ?? "VLM worker error");
    }
    if (this.state === "ready") return;
    await new Promise<void>((res, rej) => {
      this.readyWaiters.push(res);
      this.readyRejectWaiters.push(rej);
      const pend = this.pending.get(reqId);
      if (pend) {
        const origReject = pend.reject;
        pend.reject = (e) => {
          origReject(e);
          rej(e);
        };
      }
    });
  }

  /** Run VLM on a single clip (one independent inference). */
  private async analyzeClip(
    eventId: string,
    side: "left" | "right",
    video: string,
  ): Promise<VlmSidePrediction> {
    this.ensureStarted();

    const id = this.nextId++;
    const promise = new Promise<VlmClipResponse>((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
    });

    await this.waitUntilReady(id);

    if (!this.child?.stdin) {
      this.pending.delete(id);
      throw new Error("VLM worker not running");
    }
    this.child.stdin.write(
      JSON.stringify({ id, event_id: eventId, side, video }) + "\n",
    );
    const clip = await promise;
    return {
      arc: clip.arc,
      confidence: clip.confidence ?? 0,
      when: clip.when,
      evidence: clip.evidence,
      signal: clip.signal,
      review: clip.review,
    };
  }

  /**
   * Run VLM separately on each playable camera, then merge for storage.
   * Left and right are never passed to the model in one call.
   */
  async analyzeEvent(
    eventId: string,
    videos: Partial<Record<"left" | "right", string>>,
  ): Promise<VlmPredictionRecord> {
    if (!this.isAvailable()) {
      throw new Error(
        `VLM worker unavailable. Expected python at ${ARC_VLM_PYTHON} ` +
          `and ${ARC_VLM_SERVER_SCRIPT}. Run ai/scripts/setup_arc_vlm.sh first.`,
      );
    }

    const sides: Partial<Record<"left" | "right", VlmSidePrediction>> = {};
    let analyzedAt = new Date().toISOString();

    for (const side of ["left", "right"] as const) {
      const video = videos[side];
      if (!video) continue;
      const result = await this.analyzeClip(eventId, side, video);
      sides[side] = result;
      analyzedAt = new Date().toISOString();
    }

    if (!sides.left && !sides.right) {
      throw new Error("No playable media to analyze");
    }

    const merged = mergeVlmSideResults(sides, analyzedAt);
    return { event_id: eventId, ...merged };
  }
}

export const vlm = new VlmManager();
