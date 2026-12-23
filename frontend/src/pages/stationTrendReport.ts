import { jsPDF } from "jspdf";
import { autoTable } from "jspdf-autotable";
import dayjs from "dayjs";

export interface ReportAlarm {
  occurred_at: string;
  /** The line code, e.g. "tml". */
  line: string;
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

function lastY(doc: jsPDF): number {
  return (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY;
}

export interface StationCount {
  station: string;
  alarms: number;
}

export function downloadStationTrendReport(
  /** Busiest station first. */
  counts: StationCount[],
  alarms: ReportAlarm[],
  lineName: string,
  period: string,
  /** Line names by code, for the alarm list. */
  lineNames: Record<string, string>,
): void {
  const doc = new jsPDF({ orientation: "landscape", unit: "mm", format: "a4" });
  const pageWidth = doc.internal.pageSize.getWidth();
  const margin = 14;
  const contentWidth = pageWidth - margin * 2;

  const total = counts.reduce((a, c) => a + c.alarms, 0);

  // Header
  doc.setFont("helvetica", "bold");
  doc.setFontSize(18);
  doc.setTextColor(...INK);
  doc.text("Monthly Station Alarm Report", margin, 20);
  doc.setFont("helvetica", "normal");
  doc.setFontSize(9);
  doc.setTextColor(...MUTED);
  doc.text(`OACS · Overhead Line Alarm Classification System · ${lineName} · ${period} · Generated ${dayjs().format("MMM D, YYYY HH:mm")}`, margin, 26);
  doc.setDrawColor(...LINE);
  doc.line(margin, 30, pageWidth - margin, 30);

  // Summary figures
  const figures: [string, string][] = [
    ["Total alarms", String(total)],
    ["Stations with alarms", String(counts.length)],
    ["Busiest station", counts[0] ? `${counts[0].station} (${counts[0].alarms})` : "—"],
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

  const y = 54;

  // Station × month table
  autoTable(doc, {
    startY: y,
    margin: { left: margin, right: margin },
    head: [["No.", "Station", "Alarms"]],
    body: counts.map((c, i) => [i + 1, c.station, c.alarms]),
    foot: [["", "Total", total]],
    showFoot: "lastPage",
    theme: "grid",
    styles: { fontSize: 8, cellPadding: 1.8, lineColor: LINE, lineWidth: 0.1, textColor: INK, halign: "right" },
    headStyles: { fillColor: HEAD, textColor: INK, fontStyle: "bold" },
    footStyles: { fillColor: HEAD, textColor: INK, fontStyle: "bold" },
    columnStyles: { 0: { cellWidth: 16 }, 1: { cellWidth: 60 } },
    didParseCell: ({ cell, column }) => {
      if (column.index < 2) cell.styles.halign = "left";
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
    head: [["No.", "Date", "Line", "Station", "Next station", "Direction", "Chainage (m)", "Speed (km/h)"]],
    body: [...alarms]
      .sort((a, b) => dayjs(b.occurred_at).valueOf() - dayjs(a.occurred_at).valueOf())
      .map((a, i) => [
        i + 1,
        dayjs(a.occurred_at).format("MMM D, YYYY"),
        lineNames[a.line] ?? a.line.toUpperCase(),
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
      if (column.index >= 6) cell.styles.halign = "right";
    },
  });

  // Page numbers
  const pages = doc.getNumberOfPages();
  for (let page = 1; page <= pages; page++) {
    doc.setPage(page);
    doc.setFontSize(8);
    doc.setTextColor(...MUTED);
    const bottom = doc.internal.pageSize.getHeight() - 8;
    doc.text("OACS · Monthly Station Alarm Report", margin, bottom);
    doc.text(`Page ${page} of ${pages}`, pageWidth - margin, bottom, { align: "right" });
  }

  doc.save(`station_alarm_report_${dayjs().format("YYYY-MM-DD")}.pdf`);
}
