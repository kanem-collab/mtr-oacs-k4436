import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { REPO_ROOT } from "./config.js";

export interface DetectionClipInput {
  eventId: string;
  detectionId: string;
  side: "left" | "right";
  /** Inclusive bounds in source video time (ms), not UI timeline. */
  startMs: number;
  endMs: number;
  sourceMp4Rel: string;
}

function safeFileToken(s: string): string {
  return s.replace(/[^a-zA-Z0-9._-]+/g, "_").slice(0, 120);
}

/** Extract a raw (no AI overlay) sub-clip for Label Studio / retrain. */
export function extractRawDetectionClip(input: DetectionClipInput): string | null {
  const { eventId, detectionId, startMs, endMs, sourceMp4Rel } = input;
  if (!sourceMp4Rel || endMs <= startMs) return null;

  const sourceAbs = path.resolve(REPO_ROOT, sourceMp4Rel);
  if (!sourceAbs.startsWith(REPO_ROOT + path.sep) || !fs.existsSync(sourceAbs)) return null;
  if (fs.statSync(sourceAbs).size === 0) return null;

  const outRel = path
    .join("data", "curated", "verdict_clips", eventId, `${safeFileToken(detectionId)}.mp4`)
    .split(path.sep)
    .join("/");
  const outAbs = path.resolve(REPO_ROOT, outRel);
  fs.mkdirSync(path.dirname(outAbs), { recursive: true });

  const startSec = Math.max(0, startMs / 1000);
  const durationSec = Math.max(0.04, (endMs - startMs) / 1000);

  const result = spawnSync(
    "ffmpeg",
    [
      "-y",
      "-hide_banner",
      "-loglevel",
      "error",
      "-ss",
      String(startSec),
      "-i",
      sourceAbs,
      "-t",
      String(durationSec),
      "-an",
      "-c:v",
      "libx264",
      "-preset",
      "veryfast",
      "-crf",
      "23",
      "-pix_fmt",
      "yuv420p",
      "-movflags",
      "+faststart",
      outAbs,
    ],
    { encoding: "utf8" },
  );

  if (result.status !== 0 || !fs.existsSync(outAbs) || fs.statSync(outAbs).size === 0) {
    return null;
  }
  return outRel;
}