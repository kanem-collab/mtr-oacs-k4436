import { theme } from "antd";
import { useMemo } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import dayjs from "dayjs";

export interface MonthlyCount {
  month: string;
  station: string;
  alarms: number;
}

// Shades of the brand blue, busiest station darkest; the rest in grey.
const SERIES = ["#0958D9", "#1677FF", "#4096FF", "#69B1FF", "#91CAFF"];
const OTHER = "#8C8C8C";
const MONTHS_SHOWN = 12;
const OTHER_KEY = "Other stations";

export const monthLabel = (month: string) => dayjs(`${month}-01`).format("MMM YYYY");

function csvCell(value: string | number): string {
  return `"${String(value).replace(/"/g, '""')}"`;
}

/** Stations as rows, months as columns, with totals: the monthly station alarm report. */
export function monthlyReportCsv(counts: MonthlyCount[]): string {
  const months = [...new Set(counts.map((c) => c.month))].sort();
  const byStation = new Map<string, Map<string, number>>();
  for (const c of counts) {
    if (!byStation.has(c.station)) byStation.set(c.station, new Map());
    byStation.get(c.station)!.set(c.month, c.alarms);
  }
  const stationTotal = (s: string) => [...byStation.get(s)!.values()].reduce((a, b) => a + b, 0);
  const stations = [...byStation.keys()].sort((a, b) => stationTotal(b) - stationTotal(a) || a.localeCompare(b));
  const monthTotal = (m: string) => counts.filter((c) => c.month === m).reduce((a, c) => a + c.alarms, 0);

  const rows = [
    ["Station", ...months.map(monthLabel), "Total"],
    ...stations.map((s) => [s, ...months.map((m) => byStation.get(s)!.get(m) ?? 0), stationTotal(s)]),
    ["Total", ...months.map(monthTotal), counts.reduce((a, c) => a + c.alarms, 0)],
  ];
  return rows.map((r) => r.map(csvCell).join(",")).join("\n");
}

export interface ChartSeries {
  name: string;
  color: string;
}

/** The chart's rows (one per month) and series (top stations, then "Other stations"). */
export function chartData(counts: MonthlyCount[]): { rows: Record<string, string | number>[]; series: ChartSeries[] } {
  const totals = new Map<string, number>();
  for (const c of counts) totals.set(c.station, (totals.get(c.station) ?? 0) + c.alarms);
  const top = [...totals.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, SERIES.length)
    .map(([station]) => station);
  const hasOther = totals.size > top.length;

  // Every month of the last year, empty ones included, so the chart reads as a timeline.
  const latest = counts.reduce((max, c) => (c.month > max ? c.month : max), dayjs().format("YYYY-MM"));
  const months = Array.from({ length: MONTHS_SHOWN }, (_, i) =>
    dayjs(`${latest}-01`).subtract(MONTHS_SHOWN - 1 - i, "month").format("YYYY-MM"),
  );
  const rows = months.map((month) => {
    const row: Record<string, string | number> = { month: monthLabel(month) };
    for (const s of top) row[s] = 0;
    if (hasOther) row[OTHER_KEY] = 0;
    for (const c of counts.filter((c) => c.month === month)) {
      const key = top.includes(c.station) ? c.station : OTHER_KEY;
      row[key] = (row[key] as number) + c.alarms;
    }
    return row;
  });
  const series = top.map((name, i) => ({ name, color: SERIES[i] }));
  if (hasOther) series.push({ name: OTHER_KEY, color: OTHER });
  return { rows, series };
}

interface TooltipEntry {
  name?: string | number;
  value?: number | string | (number | string)[];
  color?: string;
}

function TrendTooltip({ active, payload, label }: { active?: boolean; payload?: TooltipEntry[]; label?: string }) {
  const { token } = theme.useToken();
  if (!active || !payload?.length) return null;
  const entries = [...payload].reverse();
  const total = entries.reduce((sum, e) => sum + Number(e.value ?? 0), 0);
  return (
    <div style={{
      background: token.colorBgElevated,
      border: `1px solid ${token.colorBorderSecondary}`,
      borderRadius: 8,
      boxShadow: token.boxShadowSecondary,
      padding: "8px 10px",
      fontSize: 12,
      lineHeight: "18px",
      minWidth: 150,
    }}>
      <div style={{ fontWeight: 600, marginBottom: 4 }}>{label}</div>
      {entries.map((e) => (
        <div key={String(e.name)} style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <span style={{ width: 8, height: 8, borderRadius: "50%", background: e.color, flexShrink: 0 }} />
          <span style={{ flex: 1, color: token.colorTextSecondary }}>{e.name}</span>
          <span style={{ fontVariantNumeric: "tabular-nums", color: Number(e.value) ? token.colorText : token.colorTextDisabled }}>{e.value}</span>
        </div>
      ))}
      <div style={{ display: "flex", borderTop: `1px solid ${token.colorBorderSecondary}`, marginTop: 4, paddingTop: 4, fontWeight: 600 }}>
        <span style={{ flex: 1 }}>Total</span>
        <span style={{ fontVariantNumeric: "tabular-nums" }}>{total}</span>
      </div>
    </div>
  );
}

export function StationMonthlyTrend({ counts }: { counts: MonthlyCount[] }) {
  const { rows, series } = useMemo(() => chartData(counts), [counts]);
  const { token } = theme.useToken();

  if (counts.length === 0) {
    return <div style={{ padding: 32, textAlign: "center", color: token.colorTextTertiary }}>No alarms in the last 12 months</div>;
  }

  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
        <CartesianGrid vertical={false} stroke={token.colorBorderSecondary} />
        <XAxis
          dataKey="month"
          interval={0}
          // "Dec", with the year on the first month and on each January.
          tickFormatter={(label: string, i: number) => (i === 0 || label.startsWith("Jan") ? label : label.split(" ")[0])}
          tickLine={false} axisLine={{ stroke: token.colorBorder }} tick={{ fontSize: 12, fill: token.colorTextSecondary }} />
        <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: token.colorTextSecondary }} />
        <Tooltip cursor={{ fill: token.colorFillTertiary }} content={<TrendTooltip />} />
        <Legend
          iconType="circle"
          iconSize={8}
          wrapperStyle={{ fontSize: 12, paddingTop: 8 }}
          formatter={(value) => <span style={{ color: token.colorTextSecondary }}>{value}</span>}
        />
        {series.map((s) => (
          <Bar
            key={s.name}
            dataKey={s.name}
            stackId="alarms"
            fill={s.color}
            stroke={token.colorBgContainer}
            strokeWidth={1}
            maxBarSize={40}
          />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}
