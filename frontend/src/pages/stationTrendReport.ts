import { jsPDF } from "jspdf";
import { autoTable } from "jspdf-autotable";
import dayjs from "dayjs";
import { chartData, monthLabel, type MonthlyCount } from "./StationMonthlyTrend";

export interface ReportAlarm {
  occurred_at: string;
  station: string | null;
  next_station: string | null;
  track: string | null;
  chainage: number | null;
  speed: number | null;
}

const INK: [number, number, number] = [31, 31, 31];
const MUTED: [number, number, number] = [115, 115, 115];
const LINE: [number, number, number] = [235, 235, 235];
const HEAD: [number, number, number] = [245, 247, 250];
const DIRECTION: Record<string, string> = { UP: "Up", DN: "Down" };

/** Draws the on-screen chart SVG onto a canvas, so it can go into the PDF as an image. */
async function svgToPng(svg: SVGSVGElement, scale = 2): Promise<{ data: string; width: number; height: number }> {
  const { width, height } = svg.getBoundingClientRect();
  const copy = svg.cloneNode(true) as SVGSVGElement;
  copy.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  copy.setAttribute("width", String(width));
  copy.setAttribute("height", String(height));
  copy.style.fontFamily = getComputedStyle(svg).fontFamily;
  // The PDF page is white: use light-mode chart colours even when the app is in dark mode.
  copy.querySelectorAll(".recharts-cartesian-axis-tick-value").forEach((t) => t.setAttribute("fill", "rgba(0,0,0,0.55)"));
  copy.querySelectorAll(".recharts-cartesian-grid line").forEach((l) => l.setAttribute("stroke", "#f0f0f0"));
  copy.querySelectorAll(".recharts-cartesian-axis-line").forEach((l) => l.setAttribute("stroke", "#d9d9d9"));
  copy.querySelectorAll(".recharts-bar-rectangle path").forEach((p) => p.setAttribute("stroke", "#fff"));
  const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(copy)], { type: "image/svg+xml" }));
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = width * scale;
    canvas.height = height * scale;
    const context = canvas.getContext("2d")!;
    context.fillStyle = "#fff";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    return { data: canvas.toDataURL("image/png"), width, height };
  } finally {
    URL.revokeObjectURL(url);
  }
}

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function lastY(doc: jsPDF): number {
  return (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY;
}

export async function downloadStationTrendReport(
  counts: MonthlyCount[],
  alarms: ReportAlarm[],
  chartSvg: SVGSVGElement | null,
): Promise<void> {
  const doc = new jsPDF({ orientation: "landscape", unit: "mm", format: "a4" });
  const pageWidth = doc.internal.pageSize.getWidth();
  const margin = 14;
  const contentWidth = pageWidth - margin * 2;

  const months = [...new Set(counts.map((c) => c.month))].sort();
  const total = counts.reduce((a, c) => a + c.alarms, 0);
  const byStation = new Map<string, Map<string, number>>();
  for (const c of counts) {
    if (!byStation.has(c.station)) byStation.set(c.station, new Map());
    byStation.get(c.station)!.set(c.month, c.alarms);
  }
  const stationTotal = (s: string) => [...byStation.get(s)!.values()].reduce((a, b) => a + b, 0);
  const stations = [...byStation.keys()].sort((a, b) => stationTotal(b) - stationTotal(a) || a.localeCompare(b));
  const monthTotal = (m: string) => counts.filter((c) => c.month === m).reduce((a, c) => a + c.alarms, 0);
  const busiestMonth = [...months].sort((a, b) => monthTotal(b) - monthTotal(a))[0];

  // Header
  doc.setFont("helvetica", "bold");
  doc.setFontSize(18);
  doc.setTextColor(...INK);
  doc.text("Station Alarm Trend Report", margin, 20);
  doc.setFont("helvetica", "normal");
  doc.setFontSize(9);
  doc.setTextColor(...MUTED);
  const period = months.length ? `${monthLabel(months[0])} – ${monthLabel(months[months.length - 1])}` : "No data";
  doc.text(`OACS · Overhead Line Alarm Classification System · ${period} · Generated ${dayjs().format("MMM D, YYYY HH:mm")}`, margin, 26);
  doc.setDrawColor(...LINE);
  doc.line(margin, 30, pageWidth - margin, 30);

  // Summary figures
  const figures: [string, string][] = [
    ["Total alarms", String(total)],
    ["Stations with alarms", String(stations.length)],
    ["Busiest station", stations[0] ? `${stations[0]} (${stationTotal(stations[0])})` : "—"],
    ["Busiest month", busiestMonth ? `${monthLabel(busiestMonth)} (${monthTotal(busiestMonth)})` : "—"],
  ];
  const figureWidth = contentWidth / figures.length;
  figures.forEach(([label, value], i) => {
    const x = margin + i * figureWidth;
    doc.setFontSize(8);
    doc.setTextColor(...MUTED);
    doc.text(label.toUpperCase(), x, 38);
    doc.setFontSize(13);
    doc.setTextColor(...INK);
    doc.setFont("helvetica", "bold");
    doc.text(value, x, 45);
    doc.setFont("helvetica", "normal");
  });

  // Chart
  let y = 54;
  doc.setFontSize(11);
  doc.setFont("helvetica", "bold");
  doc.text("Monthly alarms by station", margin, y);
  doc.setFont("helvetica", "normal");
  y += 4;
  if (chartSvg) {
    const chart = await svgToPng(chartSvg);
    const height = Math.min(72, (contentWidth * chart.height) / chart.width);
    const width = (height * chart.width) / chart.height;
    doc.addImage(chart.data, "PNG", margin, y, width, height);
    y += height + 4;
    // The chart's legend is HTML, so it is drawn here instead.
    let x = margin;
    doc.setFontSize(8);
    for (const s of chartData(counts).series) {
      doc.setFillColor(...hexToRgb(s.color));
      doc.circle(x + 1.2, y - 1, 1.2, "F");
      doc.setTextColor(...INK);
      doc.text(s.name, x + 4, y);
      x += doc.getTextWidth(s.name) + 10;
    }
    y += 6;
  }

  // Station × month table
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    head: [["Station", ...months.map((m) => dayjs(`${m}-01`).format("MMM YY")), "Total"]],
    body: stations.map((s) => [s, ...months.map((m) => byStation.get(s)!.get(m) ?? 0), stationTotal(s)]),
    foot: [["Total", ...months.map(monthTotal), total]],
    showFoot: "lastPage",
    theme: "grid",
    styles: { fontSize: 8, cellPadding: 1.8, lineColor: LINE, lineWidth: 0.1, textColor: INK, halign: "right" },
    headStyles: { fillColor: HEAD, textColor: INK, fontStyle: "bold" },
    footStyles: { fillColor: HEAD, textColor: INK, fontStyle: "bold" },
    columnStyles: { 0: { cellWidth: 42 } },
    didParseCell: ({ cell, column, section }) => {
      if (column.index === 0) cell.styles.halign = "left";
      if (section === "body" && column.index > 0 && cell.raw === 0) cell.styles.textColor = [200, 200, 200];
    },
  });

  // Alarm details
  doc.setFontSize(11);
  doc.setFont("helvetica", "bold");
  doc.setTextColor(...INK);
  let detailsY = lastY(doc) + 10;
  if (detailsY > doc.internal.pageSize.getHeight() - 30) {
    doc.addPage();
    detailsY = 20;
  }
  doc.text(`Alarm details (${alarms.length})`, margin, detailsY);
  autoTable(doc, {
    startY: detailsY + 3,
    margin: { left: margin, right: margin },
    head: [["Date", "Station", "Next station", "Direction", "Chainage (m)", "Speed (km/h)"]],
    body: [...alarms]
      .sort((a, b) => dayjs(b.occurred_at).valueOf() - dayjs(a.occurred_at).valueOf())
      .map((a) => [
        dayjs(a.occurred_at).format("MMM D, YYYY"),
        a.station || "—",
        a.next_station || "—",
        a.track ? DIRECTION[a.track] ?? a.track : "—",
        a.chainage !== null ? a.chainage.toFixed(0) : "—",
        a.speed !== null ? a.speed.toFixed(1) : "—",
      ]),
    theme: "striped",
    styles: { fontSize: 8, cellPadding: 1.8, textColor: INK },
    headStyles: { fillColor: HEAD, textColor: INK, fontStyle: "bold" },
    alternateRowStyles: { fillColor: [250, 250, 250] },
    didParseCell: ({ cell, column }) => {
      if (column.index >= 4) cell.styles.halign = "right";
    },
  });

  // Page numbers
  const pages = doc.getNumberOfPages();
  for (let page = 1; page <= pages; page++) {
    doc.setPage(page);
    doc.setFontSize(8);
    doc.setTextColor(...MUTED);
    const bottom = doc.internal.pageSize.getHeight() - 8;
    doc.text("OACS · Station Alarm Trend Report", margin, bottom);
    doc.text(`Page ${page} of ${pages}`, pageWidth - margin, bottom, { align: "right" });
  }

  doc.save(`station_alarm_report_${dayjs().format("YYYY-MM-DD")}.pdf`);
}
