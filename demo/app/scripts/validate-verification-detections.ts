#!/usr/bin/env tsx
/** Smoke: server EventView → mapEventToDetections + baked playback paths for demo queue. */
import fs from "node:fs";
import path from "node:path";
import { DEMO_V21_EVENT_IDS } from "../server/demoCatalog.js";
import { REPO_ROOT } from "../server/config.js";
import { store } from "../server/store.js";
import { mapEventToDetections } from "../client/src/pages/verification/mapEventToDetections.ts";
import { playbackMp4ForSide } from "../client/src/pages/verification/playbackVideo.ts";

await store.load();
await store.configureDemoV21AlarmQueue();

let failed = false;
for (const eventId of DEMO_V21_EVENT_IDS) {
  const view = store.getView(eventId);
  if (!view) {
    console.error(`FAIL ${eventId}: no catalog view`);
    failed = true;
    continue;
  }
  const equipSegs = [
    ...(view.equipment_detection.sides.left?.segments ?? []),
    ...(view.equipment_detection.sides.right?.segments ?? []),
  ];
  const sparkSegs = [
    ...(view.spark_detection.sides.left?.segments ?? []),
    ...(view.spark_detection.sides.right?.segments ?? []),
  ];
  const dets = mapEventToDetections(view, { left: 0, right: 0 });
  const ai = dets.filter((d) => d.kind === "ai");
  const sparkAi = ai.filter((d) => d.classId !== "si" && d.classId !== "overlap" && d.classId !== "neutral");
  const equipAi = ai.filter((d) => ["si", "overlap", "neutral"].includes(d.classId));
  console.log(
    `${eventId}: jsonl sparkSegs=${sparkSegs.length} equipSegs=${equipSegs.length} → ui ai=${ai.length} (spark=${sparkAi.length} equip=${equipAi.length})`,
  );
  if (equipSegs.length > 0 && equipAi.length === 0) {
    console.error(`  FAIL equipment segments in JSONL but zero equipment bars in UI`);
    failed = true;
  }
  const primary = view.metadata?.demo_primary_view === "left" ? "L" : view.metadata?.demo_primary_view === "right" ? "R" : null;
  for (const uiSide of ["L", "R"] as const) {
    const rel = playbackMp4ForSide(view, uiSide);
    if (!rel) {
      if (uiSide === primary) {
        console.error(`  FAIL primary side ${uiSide} has no playback path`);
        failed = true;
      }
      continue;
    }
    const abs = path.resolve(REPO_ROOT, rel);
    const isDetectionBake = rel.includes("detection_videos");
    if (!fs.existsSync(abs) || fs.statSync(abs).size === 0) {
      console.error(`  FAIL ${uiSide} playback missing or empty: ${rel}`);
      failed = true;
    } else {
      console.log(`  ${uiSide} playback OK (${isDetectionBake ? "detection bake" : "other"}) ${rel}`);
    }
  }
}

if (failed) process.exit(1);
console.log("OK verification detection mapping for demo queue");