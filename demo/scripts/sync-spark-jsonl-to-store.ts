#!/usr/bin/env tsx
/** Reload spark_predictions.jsonl rows into the running server's in-memory store (no catalog/queue changes). */
import fs from "node:fs";
import readline from "node:readline";
import { SPARK_PREDICTIONS_JSONL } from "../server/config.js";
import { store } from "../server/store.js";
import type { SparkDetectionResult } from "../server/types.js";

const ids = new Set(process.argv.slice(2));
if (!ids.size) {
  console.error("Usage: sync-spark-jsonl-to-store.ts EVENT_ID ...");
  process.exit(1);
}

await store.load();

const rl = readline.createInterface({
  input: fs.createReadStream(SPARK_PREDICTIONS_JSONL),
  crlfDelay: Infinity,
});

let n = 0;
for await (const line of rl) {
  if (!line.trim()) continue;
  const row = JSON.parse(line) as SparkDetectionResult;
  if (!ids.has(row.event_id)) continue;
  await store.upsertSparkDetection(row.event_id, row);
  n++;
  console.log("synced", row.event_id);
}

if (n === 0) {
  console.error("No matching rows in spark_predictions.jsonl");
  process.exit(1);
}