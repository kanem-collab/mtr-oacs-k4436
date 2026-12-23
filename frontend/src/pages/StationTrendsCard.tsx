import { DownOutlined, DownloadOutlined, FilePdfOutlined, FundOutlined } from "@ant-design/icons";
import { Alert, App, Button, Card, Dropdown, Space, Typography } from "antd";
import dayjs from "dayjs";
import { useCallback, useEffect, useRef, useState } from "react";
import { BACKEND_ORIGIN } from "../api";
import { useThemeMode } from "../main";
import { type MonthlyCount, StationMonthlyTrend, monthlyReportCsv } from "./StationMonthlyTrend";
import { type ReportAlarm, downloadStationTrendReport } from "./stationTrendReport";

const DIRECTION: Record<string, string> = { UP: "Up", DN: "Down" };

async function fetchTrends<T>(path: string): Promise<T> {
  const response = await fetch(`${BACKEND_ORIGIN}/api/v1/alarms/trends/${path}`, { credentials: "include" });
  if (!response.ok) throw new Error(`The server answered ${response.status}`);
  return response.json();
}

const fetchCounts = () => fetchTrends<MonthlyCount[]>("monthly-counts?months=12");
/** Every alarm of the period; only the exports need them, so they are fetched when one is asked for. */
const fetchDetails = () => fetchTrends<(ReportAlarm & { month: string })[]>("monthly-by-station?months=12");

function downloadCsv(csv: string, name: string) {
  const blob = new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${name}_${dayjs().format("YYYY-MM-DD")}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

function detailsCsv(alarms: (ReportAlarm & { month: string })[]): string {
  const headers = ["Month", "Station", "Next Station", "Direction", "Chainage (m)", "Speed (km/h)"];
  return [
    headers.join(","),
    ...alarms.map(
      (a) =>
        `${a.month},"${a.station ?? ""}","${a.next_station ?? ""}","${a.track ? (DIRECTION[a.track] ?? a.track) : ""}",${a.chainage ?? ""},${a.speed ?? ""}`,
    ),
  ].join("\n");
}

/** The dashboard's monthly alarms by station, with the report exports. */
export function StationTrendsCard() {
  const { message } = App.useApp();
  const { dark } = useThemeMode();
  const [counts, setCounts] = useState<MonthlyCount[]>([]);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [exporting, setExporting] = useState(false);
  const chartRef = useRef<HTMLDivElement>(null);

  const load = useCallback(() => {
    setLoading(true);
    setFailed(false);
    fetchCounts()
      .then(setCounts)
      .catch(() => setFailed(true))
      .finally(() => setLoading(false));
  }, []);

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

  const exportPdf = () =>
    runExport(async () => {
      const alarms = await fetchDetails();
      const svg = chartRef.current?.querySelector<SVGSVGElement>(".recharts-wrapper > svg") ?? null;
      await downloadStationTrendReport(counts, alarms, svg);
    });
  const exportCounts = () => runExport(() => downloadCsv(monthlyReportCsv(counts), "station_alarm_monthly"));
  const exportDetails = () =>
    runExport(async () => downloadCsv(detailsCsv(await fetchDetails()), "station_alarm_details"));

  const nothingToExport = loading || failed || counts.length === 0;

  return (
    <Card
      title={
        <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "12px 0" }}>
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
              Last 12 months, top 5 stations
            </Typography.Text>
          </div>
        </div>
      }
      loading={loading}
      extra={
        <Space.Compact>
          <Button type="primary" icon={<FilePdfOutlined />} loading={exporting} disabled={nothingToExport} onClick={exportPdf}>
            Export report
          </Button>
          <Dropdown
            trigger={["click"]}
            placement="bottomRight"
            disabled={nothingToExport || exporting}
            menu={{
              items: [
                {
                  key: "report",
                  icon: <DownloadOutlined />,
                  label: "Monthly station report (CSV)",
                  onClick: exportCounts,
                },
                { key: "alarms", icon: <DownloadOutlined />, label: "Alarm details (CSV)", onClick: exportDetails },
              ],
            }}
          >
            <Button type="primary" icon={<DownOutlined style={{ fontSize: 10 }} />} aria-label="More export formats" />
          </Dropdown>
        </Space.Compact>
      }
    >
      {failed ? (
        <Alert
          type="error"
          showIcon
          message="The monthly station trend could not be loaded"
          action={<Button onClick={load}>Try again</Button>}
        />
      ) : (
        <div ref={chartRef}>
          <StationMonthlyTrend counts={counts} />
        </div>
      )}
    </Card>
  );
}
