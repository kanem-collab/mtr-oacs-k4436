#!/usr/bin/env tsx
/** Read-only arc (VLM) metrics from catalog + human labels — does not persist anything. */
import { buildModelPerformance, buildStats } from "../server/analytics.ts";
import { store } from "../server/store.js";

store.load();

const views = store.allViews();
const perf = buildModelPerformance(views);
const stats = buildStats(views);

const pct = (x: number | null) => (x == null ? "n/a" : `${(x * 100).toFixed(1)}%`);

console.log("=== Arc detection (VLM MiniCPM vs human clip label) ===");
console.log(`Model: ${views.find((v) => v.model_prediction.model_version)?.model_prediction.model_version ?? "—"}`);
console.log(`Evaluated pairs: ${perf.evaluated} (excluded Uncertain: ${perf.excluded_uncertain})`);
console.log(`Confusion: TP=${perf.confusion.tp} FP=${perf.confusion.fp} FN=${perf.confusion.fn} TN=${perf.confusion.tn}`);
console.log(`Precision: ${pct(perf.precision)}  Recall: ${pct(perf.recall)}  F1: ${perf.f1?.toFixed(3) ?? "n/a"} (demo target ${perf.target_f1})`);
console.log(`Human labels:`, Object.fromEntries(perf.label_counts.map((x) => [x.name, x.value])));
console.log(`Retrain readiness:`, perf.readiness);

const withVlm = views.filter((v) => v.model_prediction.arc !== null).length;
const withHuman = views.filter((v) => v.human_label).length;
console.log("\n=== Corpus ===");
console.log(`Events: ${stats.total_events}, verified: ${stats.verified_events}, human True Arc: ${stats.true_arc_events}`);
console.log(`VLM analyzed (arc not null): ${withVlm}, human-labelled: ${withHuman}`);

console.log("\n=== Spark (separate head — not the VLM confusion matrix) ===");
console.log(`Spark JSONL analyzed events: ${stats.ai_spark_analyzed_events}`);
console.log(`Clip-level spark-positive (summary.detected): ${stats.ai_filtered_candidates}`);

if (perf.disagreements.length) {
  console.log(`\nFirst disagreements (up to 10):`);
  for (const d of perf.disagreements.slice(0, 10)) {
    console.log(`  ${d.event_id} ctx=${d.context_label} human=${d.human_label} model=${d.model_label} conf=${(d.confidence * 100).toFixed(0)}%`);
  }
}