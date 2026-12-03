import crypto from "node:crypto";
import fs from "node:fs";
import fs_p from "node:fs/promises";
import path from "node:path";
import { DEMO_UPLOADS_DIR, REPO_ROOT } from "./config.js";
import type { AssetInfo, CatalogRecord } from "./types.js";

export interface UploadStagedFile {
  file_id: string;
  original_name: string;
  stored_path: string;
  media_type: "video" | "image";
  size_bytes: number;
  inferred_side: "left" | "right" | "unknown";
  proposed_event_id: string;
  confidence: number;
  duration_ms: number | null;
  width: number | null;
  height: number | null;
  status: "staged" | "imported";
}

export interface UploadGroup {
  event_id: string;
  left_video?: UploadStagedFile;
  right_video?: UploadStagedFile;
  left_image?: UploadStagedFile;
  right_image?: UploadStagedFile;
  unmatched: UploadStagedFile[];
  warnings: string[];
}

export interface UploadBatch {
  batch_id: string;
  created_at: string;
  files: UploadStagedFile[];
  groups: UploadGroup[];
}

export interface UploadImportGroup {
  event_id: string;
  context_label?: string;
  left_video_id?: string;
  right_video_id?: string;
  left_image_id?: string;
  right_image_id?: string;
}

const batches = new Map<string, UploadBatch>();

function rel(abs: string): string {
  return path.relative(REPO_ROOT, abs).split(path.sep).join("/");
}

function sanitize(name: string): string {
  return name.replace(/[^\w.\- ]+/g, "_").replace(/\s+/g, "_").slice(0, 180);
}

function mediaType(file: Express.Multer.File): "video" | "image" | null {
  const ext = path.extname(file.originalname).toLowerCase();
  if (file.mimetype.startsWith("video/") || [".mp4", ".mov", ".m4v"].includes(ext)) {
    return "video";
  }
  if (file.mimetype.startsWith("image/") || [".jpg", ".jpeg", ".png"].includes(ext)) {
    return "image";
  }
  return null;
}

function inferSide(stem: string): { side: "left" | "right" | "unknown"; confidence: number } {
  const lower = ` ${stem.toLowerCase().replace(/[_\-.]+/g, " ")} `;
  if (/\b(left|lhs|lh|cam left|camera left)\b/.test(lower) || /\b(l)\b/.test(lower)) {
    return { side: "left", confidence: 0.9 };
  }
  if (/\b(right|rhs|rh|cam right|camera right)\b/.test(lower) || /\b(r)\b/.test(lower)) {
    return { side: "right", confidence: 0.9 };
  }
  return { side: "unknown", confidence: 0.2 };
}

function eventIdFromName(filename: string): string {
  const stem = path.parse(filename).name;
  const cleaned = stem
    .replace(/(^|[_\-\s.])(left|right|lhs|rhs|lh|rh|camleft|camright|cam_left|cam_right|camera_left|camera_right|l|r)(?=$|[_\-\s.])/gi, "$1")
    .replace(/[_\-\s.]+$/g, "")
    .replace(/^[_\-\s.]+/g, "")
    .replace(/[^\w.-]+/g, "_");
  return cleaned || stem.replace(/[^\w.-]+/g, "_") || `event_${Date.now()}`;
}

function groupFiles(files: UploadStagedFile[]): UploadGroup[] {
  const groups = new Map<string, UploadGroup>();
  const ensure = (event_id: string): UploadGroup => {
    const existing = groups.get(event_id);
    if (existing) return existing;
    const group: UploadGroup = { event_id, unmatched: [], warnings: [] };
    groups.set(event_id, group);
    return group;
  };

  for (const file of files) {
    const group = ensure(file.proposed_event_id);
    if (file.inferred_side === "unknown") {
      group.unmatched.push(file);
      continue;
    }
    const key =
      `${file.inferred_side}_${file.media_type}` as "left_video" | "right_video" | "left_image" | "right_image";
    if (group[key]) {
      group.unmatched.push(file);
      group.warnings.push(`Multiple ${file.inferred_side} ${file.media_type} files`);
    } else {
      group[key] = file;
    }
  }

  for (const group of groups.values()) {
    if (!group.left_video && !group.right_video) {
      group.warnings.push("No video assigned");
    }
    if (group.unmatched.length) {
      group.warnings.push(`${group.unmatched.length} unmatched file(s) need review`);
    }
  }

  return Array.from(groups.values()).sort((a, b) => a.event_id.localeCompare(b.event_id));
}

export async function stageUploads(files: Express.Multer.File[]): Promise<UploadBatch> {
  const batch_id = `upload_${new Date().toISOString().replace(/[:.]/g, "-")}_${crypto.randomBytes(3).toString("hex")}`;
  const dir = path.join(DEMO_UPLOADS_DIR, batch_id);
  await fs_p.mkdir(dir, { recursive: true });

  const staged: UploadStagedFile[] = [];
  for (const file of files) {
    const type = mediaType(file);
    if (!type) continue;
    const file_id = crypto.randomUUID();
    const safeName = `${file_id}_${sanitize(file.originalname)}`;
    const abs = path.join(dir, safeName);
    if (file.path) {
      await fs_p.rename(file.path, abs).catch(async () => {
        await fs_p.copyFile(file.path, abs);
        await fs_p.unlink(file.path).catch(() => {});
      });
    } else {
      await fs_p.writeFile(abs, file.buffer);
    }
    const stem = path.parse(file.originalname).name;
    const side = inferSide(stem);
    staged.push({
      file_id,
      original_name: file.originalname,
      stored_path: rel(abs),
      media_type: type,
      size_bytes: file.size,
      inferred_side: side.side,
      proposed_event_id: eventIdFromName(file.originalname),
      confidence: side.confidence,
      duration_ms: null,
      width: null,
      height: null,
      status: "staged",
    });
  }

  const batch: UploadBatch = {
    batch_id,
    created_at: new Date().toISOString(),
    files: staged,
    groups: groupFiles(staged),
  };
  batches.set(batch_id, batch);
  await fs_p.writeFile(path.join(dir, "staging_manifest.json"), JSON.stringify(batch, null, 2) + "\n");
  return batch;
}

export function getUploadBatch(batchId: string): UploadBatch | null {
  return batches.get(batchId) ?? null;
}

function assetInfo(relPath: string | null): AssetInfo {
  if (!relPath) return { path: null, size_bytes: 0, is_zero_byte: false, exists: false };
  const abs = path.resolve(REPO_ROOT, relPath);
  if (!fs.existsSync(abs) || !fs.statSync(abs).isFile()) {
    return { path: relPath, size_bytes: 0, is_zero_byte: false, exists: false };
  }
  const stat = fs.statSync(abs);
  return {
    path: relPath,
    size_bytes: stat.size,
    is_zero_byte: stat.size === 0,
    exists: true,
  };
}

export function buildCatalogRecords(batch: UploadBatch, importGroups: UploadImportGroup[]): CatalogRecord[] {
  const filesById = new Map(batch.files.map((f) => [f.file_id, f]));
  const now = new Date().toISOString();

  return importGroups
    .filter((g) => g.event_id?.trim())
    .map((g) => {
      const event_id = g.event_id.trim().replace(/[^\w.-]+/g, "_");
      const leftVideo = g.left_video_id ? filesById.get(g.left_video_id) : undefined;
      const rightVideo = g.right_video_id ? filesById.get(g.right_video_id) : undefined;
      const leftImage = g.left_image_id ? filesById.get(g.left_image_id) : undefined;
      const rightImage = g.right_image_id ? filesById.get(g.right_image_id) : undefined;
      const left_mp4 = leftVideo?.stored_path ?? null;
      const right_mp4 = rightVideo?.stored_path ?? null;
      const left_jpg = leftImage?.stored_path ?? null;
      const right_jpg = rightImage?.stored_path ?? null;
      const source_path = rel(path.join(DEMO_UPLOADS_DIR, batch.batch_id));
      const assets = {
        left_jpg: assetInfo(left_jpg),
        left_mp4: assetInfo(left_mp4),
        right_jpg: assetInfo(right_jpg),
        right_mp4: assetInfo(right_mp4),
      };

      return {
        event_id,
        event_date: now.slice(0, 10),
        sort_key: `${now}_${event_id}`,
        source_group: "demo_upload",
        context_label: g.context_label || "Section Insulator",
        source_path,
        aliases: [
          leftVideo?.original_name,
          rightVideo?.original_name,
          leftImage?.original_name,
          rightImage?.original_name,
        ].filter(Boolean) as string[],
        left_jpg,
        right_jpg,
        left_mp4,
        right_mp4,
        assets,
        media_complete: Boolean(
          assets.left_mp4.exists &&
            !assets.left_mp4.is_zero_byte &&
            assets.right_mp4.exists &&
            !assets.right_mp4.is_zero_byte,
        ),
        metadata: {
          overlay_arc_duration_ms: null,
          upload_batch_id: batch.batch_id,
        },
      };
    });
}
