import { spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import readline from "node:readline";
import {
  ARC_VLM_PYTHON,
  ARC_VLM_SERVER_SCRIPT,
  REPO_ROOT,
} from "./config.js";
import type { ModelPrediction } from "./types.js";

export type VlmModelState = "cold" | "loading" | "ready" | "error";

export type VlmPredictionRecord = ModelPrediction & { event_id: string };

interface PendingReq {
  resolve: (rec: VlmPredictionRecord) => void;
  reject: (err: Error) => void;
}

/**
 * Manages a single long-lived MiniCPM-V worker process. The model is loaded once
 * and kept resident in GPU memory, so every subsequent analysis (single event or
 * a whole batch) skips the multi-second load. The worker is shared across all
 * browser sessions — one resident copy of the model rather than one per user.
 */
class VlmManager {
  private child: ChildProcess | null = null;
  private rl: readline.Interface | null = null;
  state: VlmModelState = "cold";
  error: string | null = null;
  private nextId = 1;
  private pending = new Map<number, PendingReq>();
  private readyWaiters: Array<() => void> = [];
  private stderrTail = "";
  private cleanupRegistered = false;

  isAvailable(): boolean {
    return fs.existsSync(ARC_VLM_PYTHON) && fs.existsSync(ARC_VLM_SERVER_SCRIPT);
  }

  /** Kill the worker so it never outlives the server (no leaked GPU memory). */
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

  // Make sure the resident worker is torn down whenever the server stops, so a
  // killed/restarted server never orphans a multi-GB Python process on the GPU.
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
    const child = spawn(ARC_VLM_PYTHON, [ARC_VLM_SERVER_SCRIPT], {
      cwd: REPO_ROOT,
      env: {
        ...process.env,
        HF_HUB_OFFLINE: "1",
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
      for (const [, p] of this.pending) p.reject(err);
      this.pending.clear();
      this.readyWaiters = [];
      this.child = null;
      this.rl = null;
      // If it died before/while loading, treat as error; otherwise allow a
      // future request to cold-start a fresh worker.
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
    let msg: any;
    try {
      msg = JSON.parse(trimmed);
    } catch {
      return; // ignore non-JSON noise
    }
    if (msg.event === "ready") {
      this.state = "ready";
      for (const w of this.readyWaiters) w();
      this.readyWaiters = [];
      return;
    }
    if (msg.event === "error") {
      this.state = "error";
      this.error = msg.error ?? "model load failed";
      return;
    }
    if (typeof msg.id === "number") {
      const p = this.pending.get(msg.id);
      if (!p) return;
      this.pending.delete(msg.id);
      if (msg.error) {
        p.reject(new Error(msg.error));
      } else {
        const { id: _id, ...rest } = msg;
        p.resolve(rest as VlmPredictionRecord);
      }
    }
  }

  /** Analyze one clip, starting/loading the worker on first use. */
  async analyze(eventId: string, video: string): Promise<VlmPredictionRecord> {
    if (!this.isAvailable()) {
      throw new Error(
        `VLM worker unavailable. Expected python at ${ARC_VLM_PYTHON} ` +
          `and ${ARC_VLM_SERVER_SCRIPT}. Run scripts/setup_arc_vlm.sh first.`,
      );
    }
    this.ensureStarted();

    const id = this.nextId++;
    const promise = new Promise<VlmPredictionRecord>((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
    });

    if (this.state === "error") {
      this.pending.delete(id);
      throw new Error(this.error ?? "VLM worker error");
    }
    if (this.state !== "ready") {
      await new Promise<void>((res, rej) => {
        this.readyWaiters.push(res);
        // if the worker dies during load, the exit handler rejects pending.
        const pend = this.pending.get(id);
        if (pend) {
          const origReject = pend.reject;
          pend.reject = (e) => {
            origReject(e);
            rej(e);
          };
        }
      });
    }

    if (!this.child?.stdin) {
      this.pending.delete(id);
      throw new Error("VLM worker not running");
    }
    this.child.stdin.write(JSON.stringify({ id, event_id: eventId, video }) + "\n");
    return promise;
  }
}

export const vlm = new VlmManager();
