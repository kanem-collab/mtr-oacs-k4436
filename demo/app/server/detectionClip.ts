import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { REPO_ROOT } from "./config.js";

/** CFR timeline for Label Studio (matches ai/scripts/labelstudio_media.py). */
export const LABEL_STUDIO_FPS = 25;

export interface DetectionClipInput {
  eventId: string;
  detectionId: string;
  side: "left" | "right";
  /** Inclusive bounds in source video time (ms), not UI timeline. */
  startMs: number;
  endMs: number;
  sourceMp4Rel: string;
}

interface VideoProbe {
  durationSec: number;
  nbFrames: number;
  fps: number;
}

function safeFileToken(s: string): string {
  return s.replace(/[^a-zA-Z0-9._-]+/g, "_").slice(0, 120);
}

function parseFrameRate(raw: string | undefined): number {
  if (!raw || raw === "0/0") return 0;
  if (raw.includes("/")) {
    const [a, b] = raw.split("/", 2);
    const den = Number(b);
    return den ? Number(a) / den : 0;
  }
  return Number(raw);
}

function ffprobeVideo(absPath: string): VideoProbe | null {
  const result = spawnSync(
    "ffprobe",
    [
      "-v",
      "error",
      "-select_streams",
      "v:0",
      "-show_entries",
      "stream=nb_frames,r_frame_rate,avg_frame_rate,duration",
      "-show_entries",
      "format=duration",
      "-of",
      "json",
      absPath,
    ],
    { encoding: "utf8" },
  );
  if (result.status !== 0 || !result.stdout) return null;
  try {
    const data = JSON.parse(result.stdout) as {
      streams?: Array<Record<string, string>>;
      format?: { duration?: string };
    };
    const stream = data.streams?.[0];
    if (!stream) return null;
    const fps = parseFrameRate(stream.avg_frame_rate || stream.r_frame_rate) || LABEL_STUDIO_FPS;
    const streamDur = Number(stream.duration || 0);
    const formatDur = Number(data.format?.duration || 0);
    const durationSec = streamDur || formatDur;
    const nbFrames = Number(stream.nb_frames || 0);
    if (durationSec <= 0) return null;
    return { durationSec, nbFrames, fps };
  } catch {
    return null;
  }
}

/** Task video fields so LS timeline length matches the cropped MP4 (not the source event). */
export function labelStudioVideoFields(clipRel: string): { fps: number; frames_count: number } {
  const abs = path.resolve(REPO_ROOT, clipRel);
  const probe = ffprobeVideo(abs);
  if (!probe) {
    return { fps: LABEL_STUDIO_FPS, frames_count: 1 };
  }
  let frames = probe.nbFrames;
  if (frames <= 0) {
    frames = Math.max(1, Math.round(probe.durationSec * LABEL_STUDIO_FPS));
  }
  return { fps: LABEL_STUDIO_FPS, frames_count: frames };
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
  const frameCount = Math.max(1, Math.round(durationSec * LABEL_STUDIO_FPS));
  const tmpAbs = `${outAbs}.tmp.mp4`;

  const result = spawnSync(
    "ffmpeg",
    [
      "-y",
      "-hide_banner",
      "-loglevel",
      "error",
      "-fflags",
      "+discardcorrupt",
      "-i",
      sourceAbs,
      "-ss",
      startSec.toFixed(3),
      "-t",
      durationSec.toFixed(3),
      "-vf",
      `fps=${LABEL_STUDIO_FPS},format=yuv420p,setpts=PTS-STARTPTS`,
      "-c:v",
      "libx264",
      "-profile:v",
      "high",
      "-level",
      "4.0",
      "-pix_fmt",
      "yuv420p",
      "-r",
      String(LABEL_STUDIO_FPS),
      "-vsync",
      "cfr",
      "-frames:v",
      String(frameCount),
      "-an",
      "-movflags",
      "+faststart",
      tmpAbs,
    ],
    { encoding: "utf8" },
  );

  if (result.status !== 0 || !fs.existsSync(tmpAbs) || fs.statSync(tmpAbs).size === 0) {
    if (fs.existsSync(tmpAbs)) fs.unlinkSync(tmpAbs);
    return null;
  }
  if (fs.existsSync(outAbs)) fs.unlinkSync(outAbs);
  fs.renameSync(tmpAbs, outAbs);

  const probe = ffprobeVideo(outAbs);
  if (!probe || probe.durationSec <= 0) {
    fs.unlinkSync(outAbs);
    return null;
  }
  return outRel;
}