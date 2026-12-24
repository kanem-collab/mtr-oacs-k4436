import { CloseOutlined, DownOutlined, DownloadOutlined, EnvironmentOutlined, FilePdfOutlined, FundOutlined } from "@ant-design/icons";
import { Alert, App, Button, Card, Dropdown, Select, Skeleton, Space, Tooltip, Typography } from "antd";
import dayjs from "dayjs";
import { useCallback, useEffect, useRef, useState } from "react";
import { type AlarmFilterOptions, BACKEND_ORIGIN, fetchAlarmFilters } from "../api";
import { useThemeMode } from "../main";
import { type MonthlyCount, StationMonthlyTrend } from "./StationMonthlyTrend";
import { type ReportAlarm, type StationCount, downloadStationTrendReport } from "./stationTrendReport";

const DIRECTION: Record<string, string> = { UP: "Up", DN: "Down" };

async function fetchTrends<T>(path: string): Promise<T> {
  const response = await fetch(`${BACKEND_ORIGIN}/api/v1/alarms/trends/${path}`, { credentials: "include" });
  if (!response.ok) throw new Error(`The server answered ${response.status}`);
  return response.json();
}

/** An empty line means every line. */
const period = (line: string) => `months=12${line && `&line=${encodeURIComponent(line)}`}`;
const fetchCounts = (line: string) => fetchTrends<MonthlyCount[]>(`monthly-counts?${period(line)}`);
/** Every alarm of the period; only the exports need them, so they are fetched when one is asked for. */
const fetchDetails = (line: string, since: string, station?: string) =>
  fetchTrends<ReportAlarm[]>(
    `monthly-by-station?${period(line)}&since=${since}${station ? `&station=${encodeURIComponent(station)}` : ""}`,
  );

function downloadCsv(csv: string, name: string) {
  const blob = new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${name}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

const csvText = (rows: (string | number)[][]) =>
  rows.map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(",")).join("\n");

const detailsCsv = (alarms: ReportAlarm[], lineNames: Record<string, string>) =>
  csvText([
    ["Date", "Line", "Station", "Next Station", "Direction", "Chainage (m)", "Speed (km/h)"],
    ...alarms.map((a) => [
      dayjs(a.occurred_at).format("YYYY-MM-DD HH:mm"),
      lineNames[a.line] ?? a.line.toUpperCase(),
      a.station ?? "",
      a.next_station ?? "",
      a.track ? (DIRECTION[a.track] ?? a.track) : "",
      a.chainage ?? "",
      a.speed ?? "",
    ]),
  ]);

/** Alarms per station, busiest first. */
function countByStation(alarms: ReportAlarm[]): StationCount[] {
  const totals = new Map<string, number>();
  for (const { station } of alarms) totals.set(station!, (totals.get(station!) ?? 0) + 1);
  return [...totals]
    .map(([station, count]) => ({ station, alarms: count }))
    .sort((a, b) => b.alarms - a.alarms || a.station.localeCompare(b.station));
}

/** The dashboard's monthly alarms by station, with the report exports. */
export function StationTrendsCard() {
  const { message } = App.useApp();
  const { dark } = useThemeMode();
  const [counts, setCounts] = useState<MonthlyCount[]>([]);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [lines, setLines] = useState<AlarmFilterOptions["lines"]>([]);
  const [line, setLine] = useState("");
  const [station, setStation] = useState<string>();
  const latestLoad = useRef(0);

  // Without the list of lines the chart still shows every line.
  useEffect(() => {
    fetchAlarmFilters()
      .then((options) => setLines(options.lines))
      .catch(() => setLines([]));
  }, []);

  const load = useCallback(() => {
    setLoading(true);
    setFailed(false);
    // A slower answer for a line picked earlier must not replace the current one.
    const request = ++latestLoad.current;
    const current = () => request === latestLoad.current;
    fetchCounts(line)
      .then((rows) => current() && setCounts(rows))
      .catch(() => current() && setFailed(true))
      .finally(() => current() && setLoading(false));
  }, [line]);

  useEffect(load, [load]);

  const runExport = async (make: () => void | Promise<void>) => {
    setExporting(true);
    try {
      await make();
    } catch {
      message.error("Could not create the report. Try again.");
    } finally {
      setExporting(false);
    }
  };

  const stations = [...new Set(counts.map((c) => c.station))].sort((a, b) => a.localeCompare(b));
  // The exports follow the filters, so their figures match the chart.
  const picked = <T extends { station: string | null }>(rows: T[]) =>
    station ? rows.filter((row) => row.station === station) : rows;
  const shown = picked(counts);
  const lineName = lines.find((l) => l.code === line)?.name ?? "All lines";

  /** The downloads cover the month up to today: from 23 Nov when today is 23 Dec. */
  const exportLastMonth = (make: (alarms: ReportAlarm[], from: dayjs.Dayjs, fileSuffix: string) => void) =>
    runExport(async () => {
      const today = dayjs();
      const from = today.subtract(1, "month");
      const alarms = await fetchDetails(line, from.format("YYYY-MM-DD"), station);
      if (alarms.length === 0) {
        message.info(`No alarms since ${from.format("D MMM YYYY")}.`);
        return;
      }
      const range = `${from.format("YYYY-MM-DD")}_to_${today.format("YYYY-MM-DD")}`;
      make(alarms, from, `_${range}${line ? `_${line}` : ""}`);
    });

  const lineNames = Object.fromEntries(lines.map((l) => [l.code, l.name]));

  const exportPdf = () =>
    exportLastMonth((alarms, from) =>
      downloadStationTrendReport(
        countByStation(alarms),
        alarms,
        lineName,
        `${from.format("D MMM YYYY")} – ${dayjs().format("D MMM YYYY")}`,
        lineNames,
      ),
    );
  const exportCounts = () =>
    exportLastMonth((alarms, _from, suffix) =>
      downloadCsv(
        csvText([
          ["Station", "Alarms"],
          ...countByStation(alarms).map((c) => [c.station, c.alarms]),
          ["Total", alarms.length],
        ]),
        `station_alarm_monthly${suffix}`,
      ),
    );
  const exportDetails = () =>
    exportLastMonth((alarms, _from, suffix) => downloadCsv(detailsCsv(alarms, lineNames), `station_alarm_details${suffix}`));

  const nothingToExport = loading || failed || shown.length === 0;

  return (
    <Card
      title={
        // One wrapping row: the controls drop to their own line when the card is narrow.
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 12, padding: "12px 0" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div
              className="kdf-stat-icon"
              style={{ flex: "none", ...(dark ? { background: "#111d2c", color: "#3c89e8" } : {}) }}
            >
              <FundOutlined />
            </div>
            <div style={{ minWidth: 0, lineHeight: "20px" }}>
              <Typography.Text ellipsis style={{ display: "block", fontSize: "inherit" }}>
                Monthly alarms by station
              </Typography.Text>
              <Typography.Text type="secondary" ellipsis style={{ display: "block", fontSize: 12, fontWeight: 400 }}>
                Chart: last 12 months · {lineName} · {station ?? "top 5 stations"}
              </Typography.Text>
            </div>
          </div>
          <Space wrap style={{ marginInlineStart: "auto", justifyContent: "flex-end", fontWeight: 400 }}>
            <Space.Compact>
              <Select
                aria-label="Line"
                value={line}
                // A station may not be on the other line, so changing the line clears it.
                onChange={(value) => {
                  setLine(value);
                  setStation(undefined);
                }}
                options={[
                  { value: "", label: "All lines" },
                  ...lines.map((l) => ({ value: l.code, label: l.name }))
                ]}
                style={{ width: 156 }}
              />
              <Select
                allowClear
                showSearch
                aria-label="Station"
                prefix={<EnvironmentOutlined style={{ opacity: 0.45 }} />}
                placeholder="All stations"
                loading={loading}
                disabled={loading || failed}
                value={station}
                onChange={setStation}
                options={stations.map((name) => ({ value: name, label: name }))}
                popupMatchSelectWidth={false}
                style={{ width: 136 }}
              />
              <Tooltip title="Clear filters">
                <Button
                  aria-label="Clear filters"
                  icon={<CloseOutlined />}
                  disabled={!line && !station}
                  onClick={() => {
                    setLine("");
                    setStation(undefined);
                  }}
                />
              </Tooltip>
            </Space.Compact>
            <Space.Compact>
              <Button type="primary" style={{ paddingInline: 8 }} icon={<FilePdfOutlined />} loading={exporting} disabled={nothingToExport} onClick={exportPdf}>
                Export last month
              </Button>
              <Dropdown
                trigger={["click"]}
                placement="bottomRight"
                disabled={nothingToExport || exporting}
                menu={{
                  items: [
                    {
                      type: "group",
                      label: "Last month (CSV)",
                      children: [
                        { key: "report", icon: <DownloadOutlined />, label: "Station report", onClick: exportCounts },
                        { key: "alarms", icon: <DownloadOutlined />, label: "Alarm details", onClick: exportDetails },
                      ],
                    },
                  ],
                }}
              >
                <Button
                  type="primary"
                  icon={<DownOutlined style={{ fontSize: 10 }} />}
                  aria-label="More export formats"
                  style={{ width: 24, minWidth: 24 }}
                />
              </Dropdown>
            </Space.Compact>
          </Space>
        </div>
      }
    >
      {loading ? (
        <Skeleton active style={{ height: 260 }} />
      ) : failed ? (
        <Alert
          type="error"
          showIcon
          message="The monthly station trend could not be loaded"
          action={<Button onClick={load}>Try again</Button>}
        />
      ) : (
        <StationMonthlyTrend counts={shown} />
      )}
    </Card>
  );
}
