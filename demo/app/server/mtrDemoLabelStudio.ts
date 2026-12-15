import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { REPO_ROOT } from "./config.js";

export const MTR_DEMO_PROJECT_TITLE = "MTR_demo";

/** Taxonomy v0 spark tier row (Label Studio `spark_class`). */
export const MTR_DEMO_SPARK_LABELS = [
  "Normal spark",
  "Spark",
  "Excessive spark",
  "Yellow flame",
] as const;

/** Taxonomy v0 §3 false-alarm row (`false_alarm`). */
export const MTR_DEMO_FP_LABELS = [
  "Tunnel paint / label",
  "Ceiling grid",
  "Black",
  "Lighting",
  "Star",
  "Cloud",
  "Sky",
  "Building",
  "Glare / reflection",
  "Other false positive",
] as const;

export const MTR_DEMO_OHL_LABELS = [
  "Section insulator",
  "Overlap",
  "Phase break (neutral section)",
] as const;

/** Split schedule `min_verified_labels` across spark row + false-positive row. */
export function mtrDemoTargetsFromMinVerified(minVerifiedLabels: number): {
  target_spark: number;
  target_fp: number;
} {
  const total = Math.max(2, Math.round(minVerifiedLabels));
  const target_spark = Math.floor(total / 2);
  const target_fp = total - target_spark;
  return { target_spark, target_fp };
}

const SPARK_SET = new Set<string>(MTR_DEMO_SPARK_LABELS);
const FP_SET = new Set<string>(MTR_DEMO_FP_LABELS);

export interface MtrDemoLabelStudioStats {
  project_title: string;
  project_id: number | null;
  tasks_total: number;
  tasks_open: number;
  tasks_labeled: number;
  spark_labeled: number;
  fp_labeled: number;
  ohl_labeled: number;
  target_spark: number;
  target_fp: number;
  progress_spark: number;
  progress_fp: number;
  ready: boolean;
  error: string | null;
}

export function classifyMtrDemoLabel(name: string): "spark" | "fp" | "ohl" | null {
  const n = name.trim();
  if (SPARK_SET.has(n)) return "spark";
  if (FP_SET.has(n)) return "fp";
  if (MTR_DEMO_OHL_LABELS.includes(n as (typeof MTR_DEMO_OHL_LABELS)[number])) return "ohl";
  return null;
}

export function readMtrDemoLabelStudioStats(): MtrDemoLabelStudioStats {
  const empty: MtrDemoLabelStudioStats = {
    project_title: MTR_DEMO_PROJECT_TITLE,
    project_id: null,
    tasks_total: 0,
    tasks_open: 0,
    tasks_labeled: 0,
    spark_labeled: 0,
    fp_labeled: 0,
    ohl_labeled: 0,
    target_spark: 100,
    target_fp: 100,
    progress_spark: 0,
    progress_fp: 0,
    ready: false,
    error: null,
  };

  const dbPath = path.join(REPO_ROOT, "data", "labelstudio", "label_studio.sqlite3");
  if (!fs.existsSync(dbPath)) {
    return { ...empty, error: "Label Studio database not found" };
  }

  const python =
    process.env.LABEL_STUDIO_PYTHON ??
    path.join(REPO_ROOT, ".venv-labelstudio", "bin", "python");
  if (!fs.existsSync(python)) {
    return { ...empty, error: "Label Studio Python venv missing" };
  }

  const sparkJson = JSON.stringify(MTR_DEMO_SPARK_LABELS);
  const fpJson = JSON.stringify(MTR_DEMO_FP_LABELS);
  const ohlJson = JSON.stringify(MTR_DEMO_OHL_LABELS);

  const code = `
import json, sqlite3, sys
db, title, spark, fp, ohl = sys.argv[1], sys.argv[2], set(json.loads(sys.argv[3])), set(json.loads(sys.argv[4])), set(json.loads(sys.argv[5]))
spark_labels, fp_labels, ohl_labels = spark, fp, ohl
con = sqlite3.connect(db)
row = con.execute("SELECT id FROM project WHERE title = ? COLLATE NOCASE LIMIT 1", (title,)).fetchone()
if not row:
    print(json.dumps({"error": "project not found"}))
    sys.exit(0)
pid = int(row[0])
tasks_total = con.execute("SELECT COUNT(*) FROM task WHERE project_id = ?", (pid,)).fetchone()[0]
tasks_labeled = con.execute("SELECT COUNT(*) FROM task WHERE project_id = ? AND is_labeled = 1", (pid,)).fetchone()[0]
tasks_open = tasks_total - tasks_labeled

def pick_label(result):
    if not isinstance(result, list):
        return None
    for item in result:
        if item.get("type") == "videorectangle":
            labels = (item.get("value") or {}).get("labels") or []
            if labels:
                return labels[0]
        if item.get("type") == "labels":
            labels = (item.get("value") or {}).get("labels") or []
            if labels:
                return labels[0]
    return None

spark_n = fp_n = ohl_n = 0
rows = con.execute(
    """
    SELECT c.result FROM task_completion c
    JOIN task t ON t.id = c.task_id
    WHERE t.project_id = ? AND c.was_cancelled = 0
    """,
    (pid,),
).fetchall()
for (raw,) in rows:
    try:
        result = json.loads(raw) if raw else []
    except json.JSONDecodeError:
        continue
    label = pick_label(result)
    if not label:
        continue
    if label in spark_labels:
        spark_n += 1
    elif label in fp_labels:
        fp_n += 1
    elif label in ohl_labels:
        ohl_n += 1
con.close()
print(json.dumps({
    "project_id": pid,
    "tasks_total": tasks_total,
    "tasks_open": tasks_open,
    "tasks_labeled": tasks_labeled,
    "spark_labeled": spark_n,
    "fp_labeled": fp_n,
    "ohl_labeled": ohl_n,
    "error": None,
}))
`;

  const result = spawnSync(
    python,
    ["-c", code, dbPath, MTR_DEMO_PROJECT_TITLE, sparkJson, fpJson, ohlJson],
    { encoding: "utf8" },
  );
  const out = (result.stdout || "").trim();
  if (result.status !== 0 || !out) {
    return {
      ...empty,
      error: (result.stderr || "stats query failed").slice(0, 200),
    };
  }
  try {
    const body = JSON.parse(out) as Record<string, unknown>;
    if (body.error) {
      return { ...empty, error: String(body.error) };
    }
    const sparkLabeled = Number(body.spark_labeled) || 0;
    const fpLabeled = Number(body.fp_labeled) || 0;
    return {
      project_title: MTR_DEMO_PROJECT_TITLE,
      project_id: typeof body.project_id === "number" ? body.project_id : Number(body.project_id) || null,
      tasks_total: Number(body.tasks_total) || 0,
      tasks_open: Number(body.tasks_open) || 0,
      tasks_labeled: Number(body.tasks_labeled) || 0,
      spark_labeled: sparkLabeled,
      fp_labeled: fpLabeled,
      ohl_labeled: Number(body.ohl_labeled) || 0,
      target_spark: 0,
      target_fp: 0,
      progress_spark: 0,
      progress_fp: 0,
      ready: false,
      error: null,
    };
  } catch {
    return { ...empty, error: "could not parse Label Studio stats" };
  }
}