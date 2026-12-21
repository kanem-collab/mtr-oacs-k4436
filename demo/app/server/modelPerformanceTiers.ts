import fs from "node:fs";
import path from "node:path";
import { REPO_ROOT } from "./config.js";

export type MetricGroup = "spark" | "no_spark" | "equipment";

export interface ClassMetric {
  group: MetricGroup;
  name: string;
  precision: number;
  recall: number;
  f1: number;
  /** Training images that contain this class. */
  train_images: number;
}

export interface RightWrong {
  group: MetricGroup;
  right: number;
  wrong: number;
}

export interface HeldOutMetrics {
  /** True when the numbers are placeholders, so the UI can label them. */
  is_sample: boolean;
  preliminary: boolean;
  model: string;
  dataset_note: string;
  overall: { spark_f1: number; spark_map50: number; ohl_f1: number; ohl_map50: number };
  per_class: ClassMetric[];
  right_wrong: RightWrong[];
  /** Images per class the AI team says are needed for reasonable accuracy. */
  target_images_per_class: number;
}

export interface LiveMetrics {
  is_sample: boolean;
  reviewed_detections: number;
  right_wrong: RightWrong[];
  /** Why reviewers marked detections incorrect (from the Alarm Review dropdown). */
  incorrect_reasons: Array<{ reason: "wrong_box" | "wrong_class" | "false_positive"; count: number }>;
}

/** Folder of CSVs the page reads. Replace the rows with real results; no code change needed. */
export const MODEL_PERFORMANCE_DIR = path.join(REPO_ROOT, "datasets", "model_performance");

/** Reads a small CSV (no quoted cells) into rows keyed by header; the last column may contain commas. */
function readCsv(file: string): Array<Record<string, string>> {
  const full = path.join(MODEL_PERFORMANCE_DIR, file);
  const lines = fs.readFileSync(full, "utf-8").split(/\r?\n/).filter((l) => l.trim());
  const head = lines[0].split(",").map((h) => h.trim());
  return lines.slice(1).map((line) => {
    const cells = line.split(",");
    const row: Record<string, string> = {};
    head.forEach((h, i) => {
      row[h] = (i === head.length - 1 ? cells.slice(i).join(",") : cells[i] ?? "").trim();
    });
    return row;
  });
}

const readMeta = (file: string) =>
  Object.fromEntries(readCsv(file).map((r) => [r.key, r.value])) as Record<string, string>;

const readRightWrong = (file: string): RightWrong[] =>
  readCsv(file).map((r) => ({ group: r.group as MetricGroup, right: Number(r.right), wrong: Number(r.wrong) }));

export function getHeldOutMetrics(): HeldOutMetrics {
  const m = readMeta("dummy_held_out_meta.csv");
  return {
    is_sample: m.is_sample !== "false",
    preliminary: m.preliminary === "true",
    model: m.model,
    dataset_note: m.dataset_note,
    overall: {
      spark_f1: Number(m.spark_f1),
      spark_map50: Number(m.spark_map50),
      ohl_f1: Number(m.ohl_f1),
      ohl_map50: Number(m.ohl_map50),
    },
    per_class: readCsv("dummy_held_out_per_class.csv").map((r) => ({
      group: r.group as MetricGroup,
      name: r.name,
      precision: Number(r.precision),
      recall: Number(r.recall),
      f1: Number(r.f1),
      train_images: Number(r.train_images),
    })),
    right_wrong: readRightWrong("dummy_held_out_right_wrong.csv"),
    target_images_per_class: Number(m.target_images_per_class),
  };
}

export function getLiveMetrics(): LiveMetrics {
  const m = readMeta("dummy_live_meta.csv");
  const right_wrong = readRightWrong("dummy_live_right_wrong.csv");
  return {
    is_sample: m.is_sample !== "false",
    reviewed_detections: right_wrong.reduce((a, r) => a + r.right + r.wrong, 0),
    right_wrong,
    incorrect_reasons: readCsv("dummy_live_incorrect_reasons.csv").map((r) => ({
      reason: r.reason as LiveMetrics["incorrect_reasons"][number]["reason"],
      count: Number(r.count),
    })),
  };
}
