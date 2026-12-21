import fs from "node:fs";
import fs_p from "node:fs/promises";
import path from "node:path";
import { RETRAINING_DIR, RETRAIN_BATCH_JSONL } from "./config.js";
import type { EventView } from "./types.js";

/** Atypical images wait here until enough similar samples exist for a batch release. */
export const HOLDING_JSON = path.join(RETRAINING_DIR, "holding.json");

export const HOLDING_MIN_ALLOWED = 8;
export const HOLDING_MAX_ALLOWED = 10;
/** Low spark-tier confidence is the stand-in for "atypical" until similarity grouping exists. */
export const ATYPICAL_CONF_BELOW = 0.5;

export interface HoldingItem {
  event_id: string;
  /** Similarity group: the model's peak tier (or "No spark"). */
  group: string;
  reason: "low_confidence" | "manual";
  confidence: number | null;
  added_at: string;
  added_by: string;
}

interface HoldingFile {
  threshold: number;
  items: HoldingItem[];
}

export interface HoldingGroup {
  group: string;
  count: number;
  ready: boolean;
  items: HoldingItem[];
}

function read(): HoldingFile {
  try {
    const d = JSON.parse(fs.readFileSync(HOLDING_JSON, "utf-8")) as Partial<HoldingFile>;
    return { threshold: clampThreshold(d.threshold ?? HOLDING_MIN_ALLOWED), items: d.items ?? [] };
  } catch {
    return { threshold: HOLDING_MIN_ALLOWED, items: [] };
  }
}

async function write(f: HoldingFile): Promise<void> {
  await fs_p.mkdir(path.dirname(HOLDING_JSON), { recursive: true });
  await fs_p.writeFile(HOLDING_JSON, JSON.stringify(f, null, 2) + "\n");
}

function clampThreshold(n: number): number {
  return Math.min(HOLDING_MAX_ALLOWED, Math.max(HOLDING_MIN_ALLOWED, Math.round(n)));
}

export function groupOf(view: EventView): string {
  const s = view.spark_detection.summary;
  return s.peak_tier ?? (s.detected ? "Spark" : "No spark");
}

export function getHolding() {
  const f = read();
  const byGroup = new Map<string, HoldingItem[]>();
  for (const it of f.items) byGroup.set(it.group, [...(byGroup.get(it.group) ?? []), it]);
  const groups: HoldingGroup[] = [...byGroup.entries()]
    .map(([group, items]) => ({ group, items, count: items.length, ready: items.length >= f.threshold }))
    .sort((a, b) => b.count - a.count);
  return { threshold: f.threshold, min: HOLDING_MIN_ALLOWED, max: HOLDING_MAX_ALLOWED, total: f.items.length, groups };
}

export async function setHoldingThreshold(n: number) {
  const f = read();
  f.threshold = clampThreshold(n);
  await write(f);
  return getHolding();
}

export async function addToHolding(
  views: EventView[],
  eventIds: string[],
  by: string,
  reason: HoldingItem["reason"],
): Promise<number> {
  const f = read();
  const have = new Set(f.items.map((i) => i.event_id));
  const byId = new Map(views.map((v) => [v.event_id, v]));
  let added = 0;
  for (const id of eventIds) {
    const v = byId.get(id);
    if (!v || have.has(id)) continue;
    f.items.push({
      event_id: id,
      group: groupOf(v),
      reason,
      confidence: v.spark_detection.summary.peak_tier_conf ?? null,
      added_at: new Date().toISOString(),
      added_by: by,
    });
    have.add(id);
    added++;
  }
  await write(f);
  return added;
}

/** Hold every analysed, still-unverified event whose spark-tier confidence is low. */
export async function scanAtypical(views: EventView[], by: string): Promise<number> {
  const ids = views
    .filter((v) => {
      const c = v.spark_detection.summary.peak_tier_conf;
      return v.verification_status === "unverified" && typeof c === "number" && c < ATYPICAL_CONF_BELOW;
    })
    .map((v) => v.event_id);
  return addToHolding(views, ids, by, "low_confidence");
}

export async function removeFromHolding(eventId: string): Promise<boolean> {
  const f = read();
  const next = f.items.filter((i) => i.event_id !== eventId);
  if (next.length === f.items.length) return false;
  await write({ ...f, items: next });
  return true;
}

/** Release a ready group into the next retrain batch. Returns released count, or null if not ready. */
export async function releaseGroup(
  views: EventView[],
  group: string,
  by: string,
): Promise<number | null> {
  const f = read();
  const items = f.items.filter((i) => i.group === group);
  if (items.length < f.threshold) return null;
  const byId = new Map(views.map((v) => [v.event_id, v]));
  const released_at = new Date().toISOString();
  const rows = items
    .map((it) => {
      const v = byId.get(it.event_id);
      if (!v) return null;
      return JSON.stringify({
        event_id: v.event_id,
        reviewer: by,
        flagged_at: released_at,
        model_label: v.model_prediction.label,
        spark_label: it.group,
        reason: "atypical_batch_release",
        batch: "next",
        left_jpg: v.left_jpg,
        right_jpg: v.right_jpg,
        left_mp4: v.left_mp4,
        right_mp4: v.right_mp4,
      });
    })
    .filter((r): r is string => r !== null);
  fs.mkdirSync(path.dirname(RETRAIN_BATCH_JSONL), { recursive: true });
  if (rows.length) fs.appendFileSync(RETRAIN_BATCH_JSONL, rows.join("\n") + "\n");
  await write({ ...f, items: f.items.filter((i) => i.group !== group) });
  return items.length;
}
