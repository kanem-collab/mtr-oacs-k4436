import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import cors from "cors";
import express from "express";
import {
  IMPORTER_SCRIPT,
  MEDIA_ISSUES_CSV,
  PORT,
  REPO_ROOT,
  SERVE_ROOTS,
} from "./config.js";
import { buildModelPerformance, buildStats } from "./analytics.js";
import { generateExport, persistExport, type ExportName } from "./exports.js";
import { store } from "./store.js";
import { vlm } from "./vlm.js";
import type { ArcSegment, EventView } from "./types.js";

store.load();
console.log(`[oacs] loaded ${store.catalog.size} events`);

const app = express();
app.use(cors());
app.use(express.json({ limit: "2mb" }));

const DEFAULT_REVIEWER = "demo-user";

// ---------------- filtering ----------------

function splitCsv(value: unknown): string[] {
  if (typeof value !== "string" || !value) return [];
  return value.split(",").map((s) => s.trim()).filter(Boolean);
}

function applyFilters(views: EventView[], q: express.Request["query"]): EventView[] {
  const search = (q.search as string)?.toLowerCase().trim();
  const contexts = splitCsv(q.context);
  const status = q.status as string | undefined;
  const completeness = q.completeness as string | undefined;
  const predictions = splitCsv(q.prediction);
  const humanLabels = splitCsv(q.human_label);
  const hasArc = q.hasArc === "true";
  const dateFrom = q.dateFrom as string | undefined;
  const dateTo = q.dateTo as string | undefined;

  return views.filter((v) => {
    if (search && !v.event_id.toLowerCase().includes(search)) return false;
    if (contexts.length && !contexts.includes(v.context_label)) return false;
    if (status === "verified" && v.verification_status !== "verified") return false;
    if (status === "unverified" && v.verification_status !== "unverified") return false;
    if (completeness === "complete" && !v.media_complete) return false;
    if (completeness === "incomplete" && v.media_complete) return false;
    if (predictions.length && !predictions.includes(v.model_prediction.label)) return false;
    if (humanLabels.length) {
      if (!v.human_label || !humanLabels.includes(v.human_label)) return false;
    }
    if (hasArc && v.arc_segments.length === 0) return false;
    if (dateFrom && (!v.event_date || v.event_date < dateFrom)) return false;
    if (dateTo && (!v.event_date || v.event_date > dateTo)) return false;
    return true;
  });
}

// ---------------- routes ----------------

app.get("/api/health", (_req, res) => {
  res.json({ ok: true, events: store.catalog.size });
});

app.get("/api/events", (req, res) => {
  let views = applyFilters(store.allViews(), req.query);

  const sortField = (req.query.sortField as string) || "sort_key";
  const sortOrder = (req.query.sortOrder as string) === "ascend" ? 1 : -1;
  views.sort((a, b) => {
    const av = (a as any)[sortField];
    const bv = (b as any)[sortField];
    if (av === bv) return 0;
    if (av === null || av === undefined) return 1;
    if (bv === null || bv === undefined) return -1;
    return av < bv ? -sortOrder : sortOrder;
  });

  const page = Math.max(1, Number(req.query.page ?? 1));
  const pageSize = Math.min(200, Math.max(1, Number(req.query.pageSize ?? 20)));
  const total = views.length;
  const start = (page - 1) * pageSize;
  const items = views.slice(start, start + pageSize);
  res.json({ total, page, pageSize, items });
});

app.get("/api/events/:id", (req, res) => {
  const view = store.getView(req.params.id);
  if (!view) return res.status(404).json({ error: "not found" });
  res.json(view);
});

app.put("/api/events/:id/label", async (req, res) => {
  const { human_label, reviewer } = req.body ?? {};
  const view = await store.setLabel(
    req.params.id,
    human_label ?? null,
    reviewer || DEFAULT_REVIEWER,
  );
  if (!view) return res.status(404).json({ error: "not found" });
  res.json(view);
});

app.put("/api/events/:id/segments", async (req, res) => {
  const { segments, reviewer } = req.body ?? {};
  if (!Array.isArray(segments)) {
    return res.status(400).json({ error: "segments must be an array" });
  }
  const view = await store.setSegments(
    req.params.id,
    segments as ArcSegment[],
    reviewer || DEFAULT_REVIEWER,
  );
  if (!view) return res.status(404).json({ error: "not found" });
  res.json(view);
});

app.post("/api/events/:id/comments", async (req, res) => {
  const { text, author } = req.body ?? {};
  if (!text || !String(text).trim()) {
    return res.status(400).json({ error: "text required" });
  }
  const view = await store.addComment(
    req.params.id,
    author || DEFAULT_REVIEWER,
    String(text).trim(),
  );
  if (!view) return res.status(404).json({ error: "not found" });
  res.json(view);
});

app.get("/api/stats", (_req, res) => {
  res.json(buildStats(store.allViews()));
});

app.get("/api/model-performance", (_req, res) => {
  res.json(buildModelPerformance(store.allViews()));
});

app.get("/api/issues", (_req, res) => {
  if (!fs.existsSync(MEDIA_ISSUES_CSV)) return res.json({ csv: "", rows: [] });
  const csv = fs.readFileSync(MEDIA_ISSUES_CSV, "utf-8");
  const [header, ...lines] = csv.trim().split("\n");
  const cols = header.split(",");
  const rows = lines.filter(Boolean).map((line, i) => {
    const cells = line.split(",");
    const obj: Record<string, string> = { key: String(i) };
    cols.forEach((c, idx) => (obj[c] = cells[idx] ?? ""));
    return obj;
  });
  res.json({ rows });
});

app.get("/api/activity", (_req, res) => {
  res.json({ entries: [...store.activity].reverse().slice(0, 500) });
});

// ---------------- VLM analysis (persistent in-memory worker) ----------------

interface VlmJob {
  running: boolean;
  total: number;
  processed: number;
  lastEvent: string | null;
  startedAt: string | null;
  finishedAt: string | null;
  error: string | null;
}

const vlmJob: VlmJob = {
  running: false,
  total: 0,
  processed: 0,
  lastEvent: null,
  startedAt: null,
  finishedAt: null,
  error: null,
};

/** Pick the playable clip to feed the model (prefer right, fall back to left). */
function analyzableClip(view: EventView | null): string | null {
  if (!view) return null;
  const right = view.assets.right_mp4;
  if (right.exists && !right.is_zero_byte && view.right_mp4) return view.right_mp4;
  const left = view.assets.left_mp4;
  if (left.exists && !left.is_zero_byte && view.left_mp4) return view.left_mp4;
  return null;
}

// Analyze a single event through the resident worker and persist the result.
async function analyzeOne(view: EventView): Promise<EventView | null> {
  const clip = analyzableClip(view);
  if (!clip) throw new Error("No playable media to analyze");
  const pred = await vlm.analyze(view.event_id, path.resolve(REPO_ROOT, clip));
  const { event_id: _e, ...modelPrediction } = pred;
  return store.upsertPrediction(view.event_id, modelPrediction);
}

// Run the VLM on a single event (from the verification page).
app.post("/api/events/:id/run-vlm", async (req, res) => {
  const view = store.getView(req.params.id);
  if (!view) return res.status(404).json({ error: "not found" });
  if (!vlm.isAvailable()) {
    return res.status(500).json({
      error: "VLM worker unavailable. Run scripts/setup_arc_vlm.sh first.",
    });
  }
  try {
    const updated = await analyzeOne(view);
    await store.log({
      actor: DEFAULT_REVIEWER,
      action: "run_vlm_event",
      event_id: view.event_id,
      detail: updated?.model_prediction.label ?? "",
    });
    res.json(updated);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Run the VLM across all unverified events (background, reuses the worker).
app.post("/api/admin/run-vlm", (req, res) => {
  if (vlmJob.running) {
    return res.status(409).json({ ok: false, error: "VLM analysis already running" });
  }
  if (!vlm.isAvailable()) {
    return res.status(500).json({
      ok: false,
      error: "VLM worker unavailable. Run scripts/setup_arc_vlm.sh first.",
    });
  }

  // Only unverified events with a playable clip; reanalyze=true also re-runs
  // events that already have a prediction.
  const reanalyze = req.body?.reanalyze === true;
  const targets: EventView[] = [];
  for (const view of store.allViews()) {
    if (view.verification_status !== "unverified") continue;
    if (!reanalyze && view.model_prediction.arc !== null) continue;
    if (!analyzableClip(view)) continue;
    targets.push(view);
  }

  if (targets.length === 0) {
    return res.json({ ok: true, started: false, total: 0, message: "Nothing to analyze" });
  }

  vlmJob.running = true;
  vlmJob.total = targets.length;
  vlmJob.processed = 0;
  vlmJob.lastEvent = null;
  vlmJob.startedAt = new Date().toISOString();
  vlmJob.finishedAt = null;
  vlmJob.error = null;

  // Respond immediately; process in the background through the resident worker.
  res.json({ ok: true, started: true, total: targets.length });

  void (async () => {
    let lastError: string | null = null;
    for (let i = 0; i < targets.length; i++) {
      const view = targets[i];
      try {
        await analyzeOne(view);
      } catch (e) {
        lastError = `${view.event_id}: ${(e as Error).message}`;
      }
      vlmJob.processed = i + 1;
      vlmJob.lastEvent = view.event_id;
    }
    vlmJob.running = false;
    vlmJob.finishedAt = new Date().toISOString();
    vlmJob.error = lastError;
    await store.log({
      actor: DEFAULT_REVIEWER,
      action: "run_vlm",
      detail: `analyzed ${vlmJob.processed}/${vlmJob.total} events`,
    });
  })();
});

app.get("/api/admin/vlm-status", (_req, res) => {
  res.json({ ...vlmJob, ...vlm.status() });
});

app.post("/api/admin/rescan", (_req, res) => {
  const py = spawn("python3", [IMPORTER_SCRIPT], { cwd: REPO_ROOT });
  let out = "";
  let err = "";
  py.stdout.on("data", (d) => (out += d.toString()));
  py.stderr.on("data", (d) => (err += d.toString()));
  py.on("close", async (code) => {
    if (code === 0) {
      store.load();
      await store.log({ actor: DEFAULT_REVIEWER, action: "rescan", detail: out.trim() });
      res.json({ ok: true, output: out.trim(), events: store.catalog.size });
    } else {
      res.status(500).json({ ok: false, output: out.trim(), error: err.trim() });
    }
  });
  py.on("error", (e) =>
    res.status(500).json({ ok: false, error: String(e) }),
  );
});

app.get("/api/exports/:name", async (req, res) => {
  const name = req.params.name as ExportName;
  const valid: ExportName[] = [
    "arc_segments.jsonl",
    "true_arc_clips.csv",
    "training_manifest.jsonl",
    "human_labels.csv",
  ];
  if (!valid.includes(name)) return res.status(404).json({ error: "unknown export" });
  const filter = req.query.filter as
    | "true_arc"
    | "any_segment"
    | "labelled_no_arc"
    | undefined;
  const result = generateExport(name, store.allViews(), filter);
  await persistExport(result);
  await store.log({ actor: DEFAULT_REVIEWER, action: "export", detail: name });
  res.setHeader("Content-Type", result.contentType);
  res.setHeader(
    "Content-Disposition",
    `attachment; filename="${result.filename}"`,
  );
  res.send(result.body);
});

// ---------------- media streaming (range requests) ----------------

const MIME: Record<string, string> = {
  ".mp4": "video/mp4",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".png": "image/png",
};

function resolveSafe(relPath: string): string | null {
  const abs = path.resolve(REPO_ROOT, relPath);
  const ok = SERVE_ROOTS.some((root) => abs === root || abs.startsWith(root + path.sep));
  if (!ok) return null;
  return abs;
}

app.get("/api/media", (req, res) => {
  const rel = req.query.path as string;
  if (!rel) return res.status(400).send("path required");
  const abs = resolveSafe(rel);
  if (!abs || !fs.existsSync(abs) || !fs.statSync(abs).isFile()) {
    return res.status(404).send("not found");
  }
  const stat = fs.statSync(abs);
  if (stat.size === 0) return res.status(409).send("zero-byte file");

  const ext = path.extname(abs).toLowerCase();
  const contentType = MIME[ext] ?? "application/octet-stream";
  const range = req.headers.range;

  if (range) {
    const match = /bytes=(\d*)-(\d*)/.exec(range);
    let start = match && match[1] ? parseInt(match[1], 10) : 0;
    let end = match && match[2] ? parseInt(match[2], 10) : stat.size - 1;
    if (isNaN(start)) start = 0;
    if (isNaN(end) || end >= stat.size) end = stat.size - 1;
    if (start > end || start >= stat.size) {
      res.status(416).setHeader("Content-Range", `bytes */${stat.size}`);
      return res.end();
    }
    res.status(206);
    res.setHeader("Content-Range", `bytes ${start}-${end}/${stat.size}`);
    res.setHeader("Accept-Ranges", "bytes");
    res.setHeader("Content-Length", end - start + 1);
    res.setHeader("Content-Type", contentType);
    fs.createReadStream(abs, { start, end }).pipe(res);
  } else {
    res.setHeader("Content-Length", stat.size);
    res.setHeader("Content-Type", contentType);
    res.setHeader("Accept-Ranges", "bytes");
    fs.createReadStream(abs).pipe(res);
  }
});

// ---------------- static client (production build) ----------------

const clientDist = path.join(REPO_ROOT, "app", "client", "dist");
if (fs.existsSync(clientDist)) {
  app.use(express.static(clientDist));
  app.get(/^(?!\/api).*/, (_req, res) => {
    res.sendFile(path.join(clientDist, "index.html"));
  });
}

app.listen(PORT, () => {
  console.log(`[oacs] API listening on http://localhost:${PORT}`);
});
