import { lineName, stationLabel, stationOrder } from "./opmsAlarms.js";
import type { OpmsAlarm } from "./types.js";

/** How many stations get their own series in the charts; the rest are "Other". */
const TOP_STATIONS = 6;
const UNKNOWN = "__unknown__";
/** Per-row severity counts in daily/monthly rows (kept apart from station names). */
export const SERIOUS_KEY = "__serious";
export const GENERAL_KEY = "__general";
const OTHER = "Other stations";

export interface StationRow {
  station: string;
  station_label: string;
  total: number;
  prev_total: number;
  /** Percent change against the previous month; null when that month has no alarms. */
  change_pct: number | null;
  serious: number;
  general: number;
  up: number;
  down: number;
  avg_arc_ms: number | null;
  max_arc_ms: number | null;
  avg_speed_kmh: number | null;
  /** Most frequent "next station" (or section) for this station's alarms. */
  top_section: string | null;
  share_pct: number;
}

export interface StationTrend {
  month: string;
  prev_month: string;
  line: string | null;
  lines: string[];
  /** Line code -> name, e.g. tml2 -> Tuen Ma Line. */
  line_names: Record<string, string>;
  months: { month: string; total: number }[];
  data_from: string | null;
  data_to: string | null;
  totals: {
    total: number;
    prev_total: number;
    change_pct: number | null;
    serious: number;
    general: number;
    stations: number;
    days_with_alarms: number;
    busiest_station: string | null;
  };
  stations: StationRow[];
  /** Series names in chart order (top stations, then "Other stations"). */
  series: string[];
  daily: Array<{ date: string; total: number } & Record<string, number | string>>;
  monthly: Array<{ month: string; total: number } & Record<string, number | string>>;
}

export function prevMonthOf(month: string): string {
  const [y, m] = month.split("-").map(Number);
  const d = new Date(Date.UTC(y, m - 2, 1));
  return d.toISOString().slice(0, 7);
}

function daysOf(month: string): string[] {
  const [y, m] = month.split("-").map(Number);
  const n = new Date(Date.UTC(y, m, 0)).getUTCDate();
  return Array.from({ length: n }, (_, i) => `${month}-${String(i + 1).padStart(2, "0")}`);
}

function pct(now: number, before: number): number | null {
  if (!before) return null;
  return Math.round(((now - before) / before) * 1000) / 10;
}

function avg(xs: number[]): number | null {
  return xs.length ? Math.round((xs.reduce((a, b) => a + b, 0) / xs.length) * 10) / 10 : null;
}

function bump(row: Record<string, number | string>, key: string) {
  row[key] = (Number(row[key]) || 0) + 1;
}

const keyOf = (a: OpmsAlarm) => a.station ?? UNKNOWN;
const labelOf = (key: string) => (key === UNKNOWN ? "Unknown station" : stationLabel(key));

export function buildStationTrend(
  all: OpmsAlarm[],
  opts: { month?: string | null; line?: string | null } = {},
): StationTrend {
  const lines = [...new Set(all.map((a) => a.line).filter((l): l is string => !!l))].sort();
  const line = opts.line && lines.includes(opts.line) ? opts.line : null;
  const alarms = line ? all.filter((a) => a.line === line) : all;

  const monthCounts = new Map<string, number>();
  for (const a of alarms) monthCounts.set(a.month, (monthCounts.get(a.month) ?? 0) + 1);
  const months = [...monthCounts.entries()]
    .sort(([a], [b]) => (a < b ? -1 : 1))
    .map(([m, total]) => ({ month: m, total }));

  const latest = months.at(-1)?.month ?? new Date().toISOString().slice(0, 7);
  const month = opts.month && /^\d{4}-\d{2}$/.test(opts.month) ? opts.month : latest;
  const prev = prevMonthOf(month);

  const inMonth = alarms.filter((a) => a.month === month);
  const inPrev = alarms.filter((a) => a.month === prev);

  const prevByStation = new Map<string, number>();
  for (const a of inPrev) prevByStation.set(keyOf(a), (prevByStation.get(keyOf(a)) ?? 0) + 1);

  const groups = new Map<string, OpmsAlarm[]>();
  for (const a of inMonth) {
    const k = keyOf(a);
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k)!.push(a);
  }

  const stations: StationRow[] = [...groups.entries()].map(([k, list]) => {
    const sections = new Map<string, number>();
    for (const a of list) {
      const to = a.next_station ? labelOf(a.next_station) : a.section;
      if (to) sections.set(to, (sections.get(to) ?? 0) + 1);
    }
    const topSection = [...sections.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? null;
    const arcs = list.map((a) => a.arc_ms).filter((x): x is number => x !== null);
    const speeds = list.map((a) => a.speed_kmh).filter((x): x is number => x !== null);
    const prevTotal = prevByStation.get(k) ?? 0;
    return {
      station: k === UNKNOWN ? "" : k,
      station_label: labelOf(k),
      total: list.length,
      prev_total: prevTotal,
      change_pct: pct(list.length, prevTotal),
      serious: list.filter((a) => a.grade === "serious" || a.grade === "critical").length,
      general: list.filter((a) => a.grade === "general").length,
      up: list.filter((a) => a.track_direction === "up").length,
      down: list.filter((a) => a.track_direction === "down").length,
      avg_arc_ms: avg(arcs),
      max_arc_ms: arcs.length ? Math.max(...arcs) : null,
      avg_speed_kmh: avg(speeds),
      top_section: topSection,
      share_pct: inMonth.length ? Math.round((list.length / inMonth.length) * 1000) / 10 : 0,
    };
  });
  stations.sort((a, b) => b.total - a.total || stationOrder(a.station) - stationOrder(b.station));

  // Chart series: the month's busiest stations; everything else is "Other stations".
  const topKeys = stations.slice(0, TOP_STATIONS).map((s) => s.station || UNKNOWN);
  const seriesOf = (a: OpmsAlarm) => (topKeys.includes(keyOf(a)) ? labelOf(keyOf(a)) : OTHER);
  const series = topKeys.map(labelOf);
  if (stations.length > TOP_STATIONS) series.push(OTHER);

  const blank = () =>
    Object.fromEntries([...series, SERIOUS_KEY, GENERAL_KEY].map((s) => [s, 0])) as Record<
      string,
      number
    >;

  const dailyMap = new Map(daysOf(month).map((d) => [d, { date: d, total: 0, ...blank() }]));
  for (const a of inMonth) {
    const row = dailyMap.get(a.date);
    if (!row) continue;
    row.total++;
    bump(row, seriesOf(a));
    bump(row, a.grade === "serious" || a.grade === "critical" ? SERIOUS_KEY : GENERAL_KEY);
  }

  // Last 12 months up to the chosen month, split by the same stations.
  const monthly: StationTrend["monthly"] = [];
  let m = month;
  for (let i = 0; i < 12; i++) {
    monthly.unshift({ month: m, total: 0, ...blank() });
    m = prevMonthOf(m);
  }
  const monthlyIdx = new Map(monthly.map((r) => [r.month, r]));
  for (const a of alarms) {
    const row = monthlyIdx.get(a.month);
    if (!row) continue;
    row.total++;
    bump(row, seriesOf(a));
    bump(row, a.grade === "serious" || a.grade === "critical" ? SERIOUS_KEY : GENERAL_KEY);
  }

  const daily = [...dailyMap.values()];
  return {
    month,
    prev_month: prev,
    line,
    lines,
    line_names: Object.fromEntries(lines.map((l) => [l, lineName(l) ?? l])),
    months,
    data_from: alarms[0]?.datetime.slice(0, 10) ?? null,
    data_to: alarms.at(-1)?.datetime.slice(0, 10) ?? null,
    totals: {
      total: inMonth.length,
      prev_total: inPrev.length,
      change_pct: pct(inMonth.length, inPrev.length),
      serious: stations.reduce((n, s) => n + s.serious, 0),
      general: stations.reduce((n, s) => n + s.general, 0),
      stations: stations.filter((s) => s.station).length,
      days_with_alarms: daily.filter((d) => d.total > 0).length,
      busiest_station: stations[0]?.station_label ?? null,
    },
    stations,
    series,
    daily,
    monthly,
  };
}
