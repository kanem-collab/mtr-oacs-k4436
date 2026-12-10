import { spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import readline from "node:readline";
import {
  REPO_ROOT,
  SPARK_DETECT_PYTHON,
  SPARK_DETECT_SERVER_SCRIPT,
  SPARK_DUALHEAD_WEIGHTS,
  SPARK_FRAMES_DIR,
} from "./config.js";
import type { SparkDetectionResult } from "./types.js";

export type SparkModelState = "cold" | "loading" | "ready" | "error";

interface PendingReq {
  resolve: (rec: SparkDetectionResult) => void;
  reject: (err: Error) => void;
}

class SparkManager {
  private child: ChildProcess | null = null;
  private rl: readline.Interface | null = null;
  state: SparkModelState = "cold";
  error: string | null = null;
  private nextId = 1;
  private pending = new Map<number, PendingReq>();
  private readyWaiters: Array<() => void> = [];
  private readyRejectWaiters: Array<(err: Error) => void> = [];
  private stderrTail = "";
  private cleanupRegistered = false;

  isAvailable(): boolean {
    return (
      fs.existsSync(SPARK_DETECT_PYTHON) &&
      fs.existsSync(SPARK_DETECT_SERVER_SCRIPT) &&
      fs.existsSync(SPARK_DUALHEAD_WEIGHTS)
    );
  }

  status() {
    return {
      modelState: this.state,
      modelError: this.error,
      pending: this.pending.size,
    };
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

  private ensureStarted(): void {
    if (this.child) return;
    this.registerCleanup();
    this.state = "loading";
    this.error = null;
    const child = spawn(
      SPARK_DETECT_PYTHON,
      [SPARK_DETECT_SERVER_SCRIPT, "--weights", SPARK_DUALHEAD_WEIGHTS],
      {
        cwd: REPO_ROOT,
        env: { ...process.env },
      },
    );
    this.child = child;

    const rl = readline.createInterface({ input: child.stdout! });
    this.rl = rl;
    rl.on("line", (line) => this.onLine(line));

    child.stderr?.on("data", (d) => {
      const text = d.toString();
      this.stderrTail = (this.stderrTail + text).slice(-1000);
      process.stderr.write(`[spark] ${text}`);
    });

    child.on("exit", (code) => {
      const err = new Error(
        `Spark detector exited (code ${code}). ${this.stderrTail.trim().slice(-300)}`,
      );
      for (const [, p] of this.pending) {
        try {
          p.reject(err);
        } catch {
          /* keep API up */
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
    let msg: any;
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
      this.error = msg.error ?? "detector load failed";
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
        p.resolve(rest as SparkDetectionResult);
      }
    }
  }

  async analyze(
    eventId: string,
    videos: Partial<Record<"left" | "right", string>>,
    options: {
      confidenceThreshold?: number;
      bakeBaseVideos?: Partial<Record<"left" | "right", string>>;
    } = {},
  ): Promise<SparkDetectionResult> {
    if (!this.isAvailable()) {
      throw new Error(
        `Spark detector unavailable. Expected python at ${SPARK_DETECT_PYTHON}, ` +
          `script at ${SPARK_DETECT_SERVER_SCRIPT}, and weights at ${SPARK_DUALHEAD_WEIGHTS}.`,
      );
    }
    this.ensureStarted();

    const id = this.nextId++;
    const promise = new Promise<SparkDetectionResult>((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
    });

    if (this.state === "error") {
      this.pending.delete(id);
      throw new Error(this.error ?? "Spark detector error");
    }
    if (this.state !== "ready") {
      await new Promise<void>((res, rej) => {
        this.readyWaiters.push(res);
        this.readyRejectWaiters.push(rej);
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
      throw new Error("Spark detector not running");
    }
    this.child.stdin.write(
      JSON.stringify({
        id,
        event_id: eventId,
        videos,
        conf: options.confidenceThreshold,
      }) + "\n",
    );
    return promise;
  }
}

export const spark = new SparkManager();