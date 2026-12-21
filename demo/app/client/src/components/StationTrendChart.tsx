import { Empty, Segmented, Space, Typography } from "antd";
import dayjs from "dayjs";
import { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipProps,
} from "recharts";
import type { StationTrend } from "../api";

/** Must match SERIOUS_KEY / GENERAL_KEY in server/stationTrend.ts. */
const SERIOUS_KEY = "__serious";
const GENERAL_KEY = "__general";

const STATION_COLORS = ["#1677FF", "#13A8A8", "#FA8C16", "#722ED1", "#EB2F96", "#52C41A"];
const OTHER = "Other stations";
const OTHER_COLOR = "#BFBFBF";

type View = "daily" | "monthly";
type GroupBy = "station" | "severity";

interface Series {
  key: string;
  name: string;
  color: string;
}

interface Row {
  label: string;
  /** Full date or month, for the tooltip title. */
  title: string;
  total: number;
  /** False for days/months the alarm export does not cover. */
  covered: boolean;
  [key: string]: number | string | boolean;
}

function ChartTooltip({
  active,
  payload,
  dark,
  series,
}: TooltipProps<number, string> & { dark: boolean; series: Series[] }) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload as Row;
  const items = series
    .map((s) => ({ ...s, value: Number(row[s.key]) || 0 }))
    .filter((s) => s.value > 0)
    .sort((a, b) => b.value - a.value);
  return (
    <div
      style={{
        background: dark ? "#1F1F1F" : "#fff",
        border: `1px solid ${dark ? "#303030" : "#F0F0F0"}`,
        borderRadius: 8,
        padding: "10px 12px",
        boxShadow: "0 6px 16px rgba(0,0,0,0.08)",
        minWidth: 220,
        fontSize: 12,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", gap: 16, marginBottom: 6 }}>
        <strong>{row.title}</strong>
        <strong>{row.covered ? `${row.total.toLocaleString()} alarms` : "No data"}</strong>
      </div>
      {items.map((s) => (
        <div key={s.key} style={{ display: "flex", alignItems: "center", gap: 8, lineHeight: "20px" }}>
          <span style={{ width: 8, height: 8, borderRadius: 2, background: s.color, flexShrink: 0 }} />
          <span style={{ flex: 1, color: dark ? "#D9D9D9" : "#595959" }}>{s.name}</span>
          <span style={{ fontVariantNumeric: "tabular-nums" }}>{s.value.toLocaleString()}</span>
          <span style={{ width: 40, textAlign: "right", color: "#8C8C8C" }}>
            {row.total ? `${Math.round((s.value / row.total) * 100)}%` : ""}
          </span>
        </div>
      ))}
    </div>
  );
}

/** Contiguous runs of uncovered rows, as [first label, last label]. */
function gaps(rows: Row[]): [string, string][] {
  const out: [string, string][] = [];
  let start: string | null = null;
  rows.forEach((r, i) => {
    if (!r.covered && start === null) start = r.label;
    const endsRun = !r.covered && (i === rows.length - 1 || rows[i + 1].covered);
    if (endsRun && start !== null) {
      out.push([start, r.label]);
      start = null;
    }
  });
  return out;
}

export function StationTrendChart({
  trend,
  view,
  onViewChange,
  dark,
}: {
  trend: StationTrend;
  view: View;
  onViewChange: (v: View) => void;
  dark: boolean;
}) {
  const [groupBy, setGroupBy] = useState<GroupBy>("station");
  const [hidden, setHidden] = useState<Set<string>>(new Set());

  const series: Series[] = useMemo(
    () =>
      groupBy === "severity"
        ? [
            { key: SERIOUS_KEY, name: "Serious (level 1–2)", color: "#CF1322" },
            { key: GENERAL_KEY, name: "General (level 3)", color: "#FAAD14" },
          ]
        : trend.series.map((name, i) => ({
            key: name,
            name,
            color: name === OTHER ? OTHER_COLOR : STATION_COLORS[i % STATION_COLORS.length],
          })),
    [groupBy, trend.series],
  );

  const rows: Row[] = useMemo(() => {
    const dataMonths = new Set(trend.months.map((m) => m.month));
    if (view === "daily") {
      return trend.daily.map((d) => ({
        ...d,
        label: dayjs(d.date).format("D"),
        title: dayjs(d.date).format("ddd D MMM YYYY"),
        covered:
          !!trend.data_from && !!trend.data_to && d.date >= trend.data_from && d.date <= trend.data_to,
      }));
    }
    return trend.monthly.map((m) => ({
      ...m,
      label: dayjs(`${m.month}-01`).format("MMM YY"),
      title: dayjs(`${m.month}-01`).format("MMMM YYYY"),
      covered: dataMonths.has(m.month),
    }));
  }, [trend, view]);

  const covered = rows.filter((r) => r.covered);
  const visible = series.filter((s) => !hidden.has(s.key));
  // Average of what is on screen: hiding a series lowers it too.
  const shownTotal = (r: Row) => visible.reduce((n, s) => n + (Number(r[s.key]) || 0), 0);
  const average = covered.length
    ? Math.round(covered.reduce((n, r) => n + shownTotal(r), 0) / covered.length)
    : 0;
  const topKey = visible.at(-1)?.key;
  const axis = { fontSize: 11, fill: dark ? "#A6A6A6" : "#595959" };

  const toggle = (key: string) =>
    setHidden((h) => {
      const next = new Set(h);
      if (next.has(key)) next.delete(key);
      else if (next.size < series.length - 1) next.add(key); // keep at least one series
      return next;
    });

  const unit = view === "daily" ? "day" : "month";

  return (
    <>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 12,
          marginBottom: 12,
        }}
      >
        <Space size={12} wrap>
          <Segmented
            value={view}
            onChange={(v) => onViewChange(v as View)}
            options={[
              { label: "Daily", value: "daily" },
              { label: "Monthly", value: "monthly" },
            ]}
          />
          <Segmented
            value={groupBy}
            onChange={(v) => {
              setGroupBy(v as GroupBy);
              setHidden(new Set());
            }}
            options={[
              { label: "By station", value: "station" },
              { label: "By severity", value: "severity" },
            ]}
          />
        </Space>
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          {covered.length
            ? `Average ${average.toLocaleString()} alarms per ${unit} · click a legend item to hide it`
            : ""}
        </Typography.Text>
      </div>

      {covered.length === 0 ? (
        <Empty
          style={{ padding: "48px 0" }}
          description={
            view === "daily"
              ? `No alarm data for ${dayjs(`${trend.month}-01`).format("MMMM YYYY")}`
              : "No alarm data in the last 12 months"
          }
        />
      ) : (
        <div style={{ width: "100%", height: 340 }}>
          <ResponsiveContainer>
            <BarChart data={rows} margin={{ top: 16, right: 12, left: -8, bottom: 0 }} barCategoryGap="18%">
              <CartesianGrid vertical={false} stroke={dark ? "#303030" : "#F0F0F0"} />
              {gaps(rows).map(([x1, x2]) => (
                <ReferenceArea
                  key={x1}
                  x1={x1}
                  x2={x2}
                  fill={dark ? "#ffffff" : "#000000"}
                  fillOpacity={dark ? 0.04 : 0.025}
                  ifOverflow="extendDomain"
                  label={{ value: "No data", position: "insideTop", fill: "#8C8C8C", fontSize: 11 }}
                />
              ))}
              <XAxis
                dataKey="label"
                tick={axis}
                tickLine={false}
                axisLine={{ stroke: dark ? "#424242" : "#D9D9D9" }}
                interval={0}
                minTickGap={0}
              />
              <YAxis allowDecimals={false} tick={axis} tickLine={false} axisLine={false} width={48} />
              <Tooltip
                cursor={{ fill: dark ? "rgba(255,255,255,0.06)" : "rgba(0,0,0,0.04)" }}
                content={<ChartTooltip dark={dark} series={visible} />}
              />
              <ReferenceLine
                y={average}
                stroke={dark ? "#8C8C8C" : "#595959"}
                strokeDasharray="4 4"
                ifOverflow="extendDomain"
                label={{
                  value: `avg ${average.toLocaleString()}`,
                  position: "insideTopRight",
                  fill: dark ? "#A6A6A6" : "#595959",
                  fontSize: 11,
                }}
              />
              <Legend
                wrapperStyle={{ fontSize: 12, paddingTop: 8, cursor: "pointer" }}
                onClick={(e) => toggle(String(e.dataKey))}
                formatter={(value: string, entry) => (
                  <span
                    style={{
                      color: dark ? "#D9D9D9" : "#595959",
                      opacity: hidden.has(String(entry.dataKey)) ? 0.35 : 1,
                      textDecoration: hidden.has(String(entry.dataKey)) ? "line-through" : "none",
                    }}
                  >
                    {value}
                  </span>
                )}
              />
              {series.map((s) => (
                <Bar
                  key={s.key}
                  dataKey={s.key}
                  name={s.name}
                  stackId="alarms"
                  fill={s.color}
                  hide={hidden.has(s.key)}
                  maxBarSize={40}
                  radius={s.key === topKey ? [4, 4, 0, 0] : 0}
                  isAnimationActive={false}
                />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </>
  );
}
