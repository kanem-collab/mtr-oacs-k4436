import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";
import type { StationTrend } from "./stationTrend.js";

function csvCell(value: unknown): string {
  const s = value === null || value === undefined ? "" : String(value);
  return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}

function monthName(month: string): string {
  const [y, m] = month.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, 1)).toLocaleString("en-GB", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

export function reportFilename(t: StationTrend, ext: "csv" | "html" | "pdf"): string {
  return `station_alarm_report_${t.month}${t.line ? `_${t.line}` : ""}.${ext}`;
}

const CHROME_CANDIDATES = [
  process.env.CHROME_PATH,
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/Applications/Chromium.app/Contents/MacOS/Chromium",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
  "/usr/bin/chromium-browser",
].filter((p): p is string => !!p);

function chromeExecutable(): string | null {
  return CHROME_CANDIDATES.find((p) => fs.existsSync(p)) ?? null;
}

/** Render the printable HTML report to a PDF with headless Chrome. */
export async function stationReportPdf(html: string): Promise<Buffer> {
  const chrome = chromeExecutable();
  if (!chrome) {
    throw new Error("Chrome is required to export the PDF report");
  }
  const dir = await fs.promises.mkdtemp(path.join(os.tmpdir(), "oacs-report-"));
  const htmlPath = path.join(dir, "report.html");
  const pdfPath = path.join(dir, "report.pdf");
  try {
    await fs.promises.writeFile(htmlPath, html, "utf8");
    await new Promise<void>((resolve, reject) => {
      const child = spawn(
        chrome,
        [
          "--headless=new",
          "--disable-gpu",
          "--no-pdf-header-footer",
          `--print-to-pdf=${pdfPath}`,
          pathToFileURL(htmlPath).href,
        ],
        { stdio: ["ignore", "pipe", "pipe"] },
      );
      let stderr = "";
      child.stderr.on("data", (chunk) => {
        stderr += String(chunk);
      });
      child.on("error", reject);
      child.on("close", (code) => {
        if (code === 0 && fs.existsSync(pdfPath)) resolve();
        else reject(new Error(stderr.trim() || `Chrome PDF export failed (${code})`));
      });
    });
    return await fs.promises.readFile(pdfPath);
  } finally {
    await fs.promises.rm(dir, { recursive: true, force: true });
  }
}

/** One row per station, plus a total row. UTF-8 with BOM so Excel shows the Chinese names. */
export function stationReportCsv(t: StationTrend): string {
  const headers = [
    "Station",
    "Station (OPMS)",
    `Alarms ${t.month}`,
    `Alarms ${t.prev_month}`,
    "Change %",
    "Share %",
    "Serious (level 1-2)",
    "General (level 3)",
    "Up track",
    "Down track",
    "Avg arc ms",
    "Max arc ms",
    "Avg speed km/h",
    "Most alarms towards",
  ];
  const lines = [headers.join(",")];
  for (const s of t.stations) {
    lines.push(
      [
        s.station_label,
        s.station,
        s.total,
        s.prev_total,
        s.change_pct,
        s.share_pct,
        s.serious,
        s.general,
        s.up,
        s.down,
        s.avg_arc_ms,
        s.max_arc_ms,
        s.avg_speed_kmh,
        s.top_section,
      ]
        .map(csvCell)
        .join(","),
    );
  }
  lines.push(
    [
      "Total",
      "",
      t.totals.total,
      t.totals.prev_total,
      t.totals.change_pct,
      100,
      t.totals.serious,
      t.totals.general,
      t.stations.reduce((n, s) => n + s.up, 0),
      t.stations.reduce((n, s) => n + s.down, 0),
      "",
      "",
      "",
      "",
    ]
      .map(csvCell)
      .join(","),
  );
  return "\uFEFF" + lines.join("\n") + "\n";
}

const esc = (v: unknown) =>
  String(v ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

const fmt = (n: number | null | undefined, suffix = "") =>
  n === null || n === undefined ? "—" : `${n.toLocaleString("en-GB")}${suffix}`;

function change(p: number | null): string {
  if (p === null) return '<span class="muted">—</span>';
  const cls = p > 0 ? "up" : p < 0 ? "down" : "muted";
  return `<span class="${cls}">${p > 0 ? "+" : ""}${p}%</span>`;
}

/** Printable A4 report; the browser's "Save as PDF" turns it into the PDF. */
export function stationReportHtml(t: StationTrend, generatedAt = new Date()): string {
  const title = `Monthly station alarm report — ${monthName(t.month)}`;
  const max = Math.max(1, ...t.daily.map((d) => d.total));
  const bars = t.daily
    .map(
      (d) =>
        `<div class="bar" title="${esc(d.date)}: ${d.total}"><div class="track"><span style="height:${Math.round(
          (d.total / max) * 100,
        )}%"></span></div><em>${Number(d.date.slice(8))}</em></div>`,
    )
    .join("");
  const rows = t.stations
    .map(
      (s) => `<tr>
  <td><strong>${esc(s.station_label)}</strong>${s.station ? `<div class="muted">${esc(s.station)}</div>` : ""}</td>
  <td class="n">${fmt(s.total)}</td>
  <td class="n">${fmt(s.prev_total)}</td>
  <td class="n">${change(s.change_pct)}</td>
  <td class="n">${fmt(s.share_pct, "%")}</td>
  <td class="n">${fmt(s.serious)}</td>
  <td class="n">${fmt(s.general)}</td>
  <td class="n">${fmt(s.up)} / ${fmt(s.down)}</td>
  <td class="n">${fmt(s.avg_arc_ms)}</td>
  <td class="n">${fmt(s.max_arc_ms)}</td>
  <td class="n">${fmt(s.avg_speed_kmh)}</td>
  <td>${esc(s.top_section ?? "—")}</td>
</tr>`,
    )
    .join("\n");

  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>${esc(title)}</title>
<style>
  @page { size: A4 landscape; margin: 12mm; }
  * { box-sizing: border-box; }
  body { font: 12px/1.45 -apple-system, "Segoe UI", Roboto, "Noto Sans SC", sans-serif; color: #1f1f1f; margin: 24px; }
  h1 { font-size: 20px; margin: 0 0 2px; }
  h2 { font-size: 14px; margin: 22px 0 8px; }
  .muted { color: #8c8c8c; font-size: 11px; }
  .meta { color: #595959; margin-bottom: 16px; }
  .cards { display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; }
  .card { border: 1px solid #e5e5e5; border-radius: 8px; padding: 10px 12px; }
  .card b { display: block; font-size: 20px; margin-top: 2px; }
  table { width: 100%; border-collapse: collapse; }
  th, td { padding: 6px 8px; border-bottom: 1px solid #eee; text-align: left; vertical-align: top; }
  th { background: #fafafa; font-weight: 600; font-size: 11px; color: #595959; }
  td.n, th.n { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
  tfoot td { font-weight: 600; border-top: 2px solid #d9d9d9; }
  .up { color: #cf1322; } .down { color: #389e0d; }
  .chart { display: flex; gap: 2px; padding-top: 4px; }
  .bar { flex: 1; display: flex; flex-direction: column; align-items: center; }
  .track { height: 110px; width: 100%; display: flex; align-items: flex-end; border-bottom: 1px solid #d9d9d9; }
  .bar span { width: 100%; background: #1677ff; border-radius: 2px 2px 0 0; min-height: 1px; }
  .bar em { font-style: normal; font-size: 9px; color: #8c8c8c; margin-top: 2px; }
  .toolbar { position: fixed; top: 16px; right: 24px; }
  .toolbar button { font: inherit; padding: 6px 14px; border-radius: 6px; border: 1px solid #1677ff; background: #1677ff; color: #fff; cursor: pointer; }
  @media print { .toolbar { display: none; } body { margin: 0; } tr { break-inside: avoid; } }
</style>
</head>
<body>
<div class="toolbar"><button onclick="window.print()">Save as PDF</button></div>
<h1>${esc(title)}</h1>
<div class="meta">
  ${t.line ? `Line: ${esc(t.line_names[t.line] ?? t.line)} · ` : ""}Compared with ${esc(monthName(t.prev_month))} ·
  Source: OPMS alarm export (${esc(t.data_from ?? "—")} to ${esc(t.data_to ?? "—")}) ·
  Generated ${esc(generatedAt.toISOString().slice(0, 16).replace("T", " "))} UTC
</div>

<div class="cards">
  <div class="card">Alarms this month<b>${fmt(t.totals.total)}</b><span class="muted">${fmt(t.totals.prev_total)} last month ${change(t.totals.change_pct)}</span></div>
  <div class="card">Serious (level 1–2)<b>${fmt(t.totals.serious)}</b></div>
  <div class="card">General (level 3)<b>${fmt(t.totals.general)}</b></div>
  <div class="card">Stations with alarms<b>${fmt(t.totals.stations)}</b><span class="muted">${fmt(t.totals.days_with_alarms)} days with alarms</span></div>
  <div class="card">Busiest station<b style="font-size:15px">${esc(t.totals.busiest_station ?? "—")}</b></div>
</div>

<h2>Alarms per day</h2>
<div class="chart">${bars}</div>

<h2>Alarms by station</h2>
<table>
  <thead><tr>
    <th>Station</th><th class="n">This month</th><th class="n">Last month</th><th class="n">Change</th><th class="n">Share</th>
    <th class="n">Serious</th><th class="n">General</th><th class="n">Up / Down</th>
    <th class="n">Avg arc ms</th><th class="n">Max arc ms</th><th class="n">Avg km/h</th><th>Most alarms towards</th>
  </tr></thead>
  <tbody>
${rows || '<tr><td colspan="12" class="muted">No alarms this month.</td></tr>'}
  </tbody>
  <tfoot><tr>
    <td>Total</td><td class="n">${fmt(t.totals.total)}</td><td class="n">${fmt(t.totals.prev_total)}</td>
    <td class="n">${change(t.totals.change_pct)}</td><td class="n">100%</td>
    <td class="n">${fmt(t.totals.serious)}</td><td class="n">${fmt(t.totals.general)}</td>
    <td class="n">${fmt(t.stations.reduce((n, s) => n + s.up, 0))} / ${fmt(t.stations.reduce((n, s) => n + s.down, 0))}</td>
    <td></td><td></td><td></td><td></td>
  </tr></tfoot>
</table>
</body>
</html>
`;
}
