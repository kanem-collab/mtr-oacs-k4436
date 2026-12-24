import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ClassMetric, MetricGroup, RightWrong } from "../api";

export const GROUP_LABEL: Record<MetricGroup, string> = {
  spark: "Spark",
  no_spark: "No spark (false alarm)",
  equipment: "Equipment",
};

const BLUE = "#1677ff";
const BLUE_MID = "#69b1ff";
const BLUE_LIGHT = "#bae0ff";
const RED = "#ff7875";
const GRID = "rgba(140,140,140,0.2)";
const AXIS = { fontSize: 12, fill: "#8c8c8c" };

/** Precision, recall and F1 for each class, as grouped horizontal bars. */
export function PerClassChart({ rows }: { rows: ClassMetric[] }) {
  const data = rows.map((r) => ({
    name: r.name,
    Precision: Math.round(r.precision * 100),
    Recall: Math.round(r.recall * 100),
    F1: Math.round(r.f1 * 100),
  }));
  return (
    <ResponsiveContainer width="100%" height={rows.length * 54 + 50}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 36, bottom: 0, left: 16 }} barCategoryGap={10} barGap={2}>
        <CartesianGrid horizontal={false} stroke={GRID} />
        <XAxis type="number" domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={AXIS} axisLine={false} tickLine={false} />
        <YAxis type="category" dataKey="name" width={170} tick={{ fontSize: 11 }} axisLine={false} tickLine={false} />
        <Tooltip formatter={(v) => `${v}%`} cursor={{ fill: "rgba(140,140,140,0.08)" }} />
        <Legend verticalAlign="top" align="right" iconType="square" iconSize={10} wrapperStyle={{ fontSize: 12, paddingBottom: 12 }} />
        <Bar dataKey="Precision" fill={BLUE_LIGHT} barSize={9} radius={[0, 3, 3, 0]} />
        <Bar dataKey="Recall" fill={BLUE_MID} barSize={9} radius={[0, 3, 3, 0]} />
        <Bar dataKey="F1" fill={BLUE} barSize={9} radius={[0, 3, 3, 0]}>
          <LabelList dataKey="F1" position="right" formatter={(v: number) => `${v}%`} style={{ fontSize: 12, fontWeight: 600 }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

const hideZero = (v: unknown) => (v === 0 ? "" : String(v));

/** Right vs wrong as stacked bars, per group (spark / no-spark / equipment) or per named class. */
export function RightWrongChart({ rows, height, barSize = 22 }: { rows: Array<RightWrong & { name?: string }>; height?: number; barSize?: number }) {
  const data = rows.map((r) => {
    const t = r.right + r.wrong;
    return {
      name: `${r.name ?? GROUP_LABEL[r.group]}${t ? ` · ${Math.round((r.right / t) * 100)}%` : ""}`,
      Right: r.right,
      Wrong: r.wrong,
    };
  });
  return (
    <ResponsiveContainer width="100%" height={height ?? rows.length * 62 + 50}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 12, bottom: 0, left: 0 }} barCategoryGap={12}>
        <CartesianGrid horizontal={false} stroke={GRID} />
        <XAxis type="number" hide />
        <YAxis type="category" dataKey="name" width={185} tick={{ fontSize: 12 }} axisLine={false} tickLine={false} />
        <Tooltip cursor={{ fill: "rgba(140,140,140,0.08)" }} />
        <Legend verticalAlign="top" align="right" iconType="square" iconSize={10} wrapperStyle={{ fontSize: 12, paddingBottom: 12 }} />
        <Bar dataKey="Right" stackId="a" fill={BLUE} barSize={barSize}>
          <LabelList dataKey="Right" position="center" formatter={hideZero} style={{ fill: "#fff", fontSize: 12 }} />
        </Bar>
        <Bar dataKey="Wrong" stackId="a" fill={RED} barSize={barSize} radius={[0, 3, 3, 0]}>
          <LabelList dataKey="Wrong" position="center" formatter={hideZero} style={{ fill: "#fff", fontSize: 12 }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
