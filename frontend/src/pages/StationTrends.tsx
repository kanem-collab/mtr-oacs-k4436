import { PageContainer } from "@ant-design/pro-components";
import { Button, Space, Table, Spin, message, Select, Input, DatePicker, Dropdown, theme } from "antd";
import { DownOutlined, DownloadOutlined, FilePdfOutlined } from "@ant-design/icons";
import { useEffect, useRef, useState, useMemo } from "react";
import dayjs from "dayjs";
import { PageHead } from "../components/ListPage";
import { BACKEND_ORIGIN } from "../api";
import { TablePager } from "../components/TablePager";
import { kodiflyTokens } from "../theme";
import { type MonthlyCount, StationMonthlyTrend, monthlyReportCsv } from "./StationMonthlyTrend";
import { downloadStationTrendReport } from "./stationTrendReport";

interface TrendData {
  month: string;
  station: string;
  next_station: string | null;
  track: string | null;
  chainage: number | null;
  speed: number | null;
  occurred_at: string;
}

function downloadCsv(csv: string, name: string) {
  const blob = new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${name}_${dayjs().format("YYYY-MM-DD")}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

export function StationTrendsPage() {
  const { token } = theme.useToken();
  const [data, setData] = useState<TrendData[]>([]);
  const [loading, setLoading] = useState(true);
  const [counts, setCounts] = useState<MonthlyCount[]>([]);
  const [countsLoading, setCountsLoading] = useState(true);

  useEffect(() => {
    fetch(`${BACKEND_ORIGIN}/api/v1/alarms/trends/monthly-counts?months=12`, { credentials: "include" })
      .then((response) => {
        if (!response.ok) throw new Error("Failed to fetch monthly counts");
        return response.json();
      })
      .then(setCounts)
      .catch(() => message.error("Failed to load the monthly station trend"))
      .finally(() => setCountsLoading(false));
  }, []);

  useEffect(() => {
    const fetchTrends = async () => {
      try {
        const response = await fetch(`${BACKEND_ORIGIN}/api/v1/alarms/trends/monthly-by-station`, {
          credentials: 'include',
        });
        if (!response.ok) throw new Error("Failed to fetch trends");
        const trends = await response.json();
        setData(trends);
      } catch (err) {
        message.error("Failed to load station trends");
      } finally {
        setLoading(false);
      }
    };
    fetchTrends();
  }, []);


  const exportCSV = () => {
    const headers = ["Month", "Station", "Next Station", "Direction", "Chainage (m)", "Speed (km/h)"];
    const csv = [
      headers.join(","),
      ...filteredData.map((row) =>
        `${row.month},"${row.station}","${row.next_station || ''}","${row.track ? (directionMap[row.track] || row.track) : ''}",${row.chainage || ''},${row.speed || ''}`
      ),
    ].join("\n");

    downloadCsv(csv, "station_alarm_details");
  };

  const exportReport = () => downloadCsv(monthlyReportCsv(counts), "station_alarm_monthly");

  const chartRef = useRef<HTMLDivElement>(null);
  const [exporting, setExporting] = useState(false);
  const exportPdf = async () => {
    setExporting(true);
    try {
      const svg = chartRef.current?.querySelector<SVGSVGElement>(".recharts-wrapper > svg") ?? null;
      await downloadStationTrendReport(counts, filteredData, svg);
    } catch {
      message.error("Could not create the PDF report");
    } finally {
      setExporting(false);
    }
  };

  const directionMap: Record<string, string> = {
    "UP": "Up",
    "DN": "Down",
  };

  const [filters, setFilterValues] = useState<{ station: string; from: string; to: string; direction: string }>({
    station: "",
    from: "",
    to: "",
    direction: "",
  });
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const tableRef = useRef<HTMLDivElement>(null);

  /** Any change of filter starts again from the first page. */
  const setFilters = (next: typeof filters) => {
    setCurrentPage(1);
    setFilterValues(next);
  };
  /** Opens a page at its first row, when the top of the table has scrolled out of view. */
  const goToPage = (page: number) => {
    setCurrentPage(page);
    const table = tableRef.current;
    if (table && table.getBoundingClientRect().top < kodiflyTokens.headerHeight) table.scrollIntoView({ block: "start" });
  };

  const filteredData = useMemo(() => {
    return data.filter(item => {
      if (filters.station && !item.station?.toLowerCase().includes(filters.station.toLowerCase())) return false;
      // Either end may be left open; both ends are inclusive days.
      const day = item.occurred_at ? dayjs(item.occurred_at).format("YYYY-MM-DD") : "";
      if (filters.from && (!day || day < filters.from)) return false;
      if (filters.to && (!day || day > filters.to)) return false;
      if (filters.direction && item.track !== filters.direction) return false;
      return true;
    });
  }, [data, filters]);

  const stations = useMemo(() => [...new Set(data.map(d => d.station).filter(Boolean))].sort(), [data]);
  const directions = useMemo(() => [...new Set(data.map(d => d.track).filter((t): t is string => Boolean(t)))], [data]);

  const columns = [
    {
      title: "Month",
      dataIndex: "month",
      key: "month",
      width: 140,
      render: (_: string, row: TrendData) => row.occurred_at ? dayjs(row.occurred_at).format("MMM D, YYYY") : "—",
      sorter: (a: TrendData, b: TrendData) => dayjs(a.occurred_at).valueOf() - dayjs(b.occurred_at).valueOf(),
    },
    {
      title: "Station",
      dataIndex: "station",
      key: "station",
      width: 150,
      render: (val: string | null) => val || "—",
    },
    {
      title: "Next Station",
      dataIndex: "next_station",
      key: "next_station",
      width: 150,
      render: (val: string | null) => val || "—"
    },
    {
      title: "Direction",
      dataIndex: "track",
      key: "track",
      width: 100,
      render: (val: string | null) => val ? (directionMap[val] || val) : "—"
    },
    {
      title: "Chainage (m)",
      dataIndex: "chainage",
      key: "chainage",
      width: 120,
      render: (val: number | null) => val !== null ? val.toFixed(0) : "—",
      sorter: (a: TrendData, b: TrendData) => (a.chainage || 0) - (b.chainage || 0)
    },
    {
      title: "Speed (km/h)",
      dataIndex: "speed",
      key: "speed",
      width: 120,
      render: (val: number | null) => val !== null ? val.toFixed(1) : "—",
      sorter: (a: TrendData, b: TrendData) => (a.speed || 0) - (b.speed || 0)
    },
  ];

  return (
    <PageContainer pageHeaderRender={false}>
      <PageHead
        title="Station Trends"
        lede="Monthly alarm counts by station with location details (station, next station, direction, chainage, speed)"
        extra={
          <Space.Compact>
            <Button
              type="primary"
              icon={<FilePdfOutlined />}
              loading={exporting}
              disabled={loading || countsLoading || counts.length === 0}
              onClick={exportPdf}
            >
              Export report
            </Button>
            <Dropdown
              trigger={["click"]}
              placement="bottomRight"
              menu={{
                items: [
                  { key: "report", icon: <DownloadOutlined />, label: "Monthly station report (CSV)", disabled: counts.length === 0, onClick: exportReport },
                  { key: "alarms", icon: <DownloadOutlined />, label: "Alarm details (CSV)", disabled: filteredData.length === 0, onClick: exportCSV },
                ],
              }}
            >
              <Button type="primary" icon={<DownOutlined style={{ fontSize: 10 }} />} aria-label="More export formats" />
            </Dropdown>
          </Space.Compact>
        }
      />

      <div style={{
        border: `1px solid ${token.colorBorderSecondary}`,
        borderRadius: 8,
        backgroundColor: token.colorBgContainer,
        padding: "16px 16px 8px",
        marginBottom: 24,
      }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 12 }}>
          <h2 style={{ fontSize: 15, fontWeight: 600, margin: 0 }}>Monthly alarms by station</h2>
          <span style={{ fontSize: 12, color: token.colorTextTertiary }}>Last 12 months · top 5 stations</span>
        </div>
        <Spin spinning={countsLoading}>
          <div ref={chartRef}>
            <StationMonthlyTrend counts={counts} />
          </div>
        </Spin>
      </div>

      <Spin spinning={loading}>
        <div ref={tableRef} style={{
          // Stops below the fixed page header when scrolled to.
          scrollMarginTop: kodiflyTokens.headerHeight + 16,
          border: `1px solid ${token.colorBorderSecondary}`,
          borderRadius: 8,
          overflow: "hidden",
          backgroundColor: token.colorBgContainer,
          boxShadow: "0 1px 2px 0 rgba(0, 0, 0, 0.03), 0 1px 6px -1px rgba(0, 0, 0, 0.02), 0 2px 4px 0 rgba(0, 0, 0, 0.02)"
        }}>
          <div style={{ padding: 16, borderBottom: `1px solid ${token.colorBorderSecondary}`, display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
            <Input
              placeholder="Search station..."
              value={filters.station}
              onChange={(e) => setFilters({ ...filters, station: e.target.value })}
              style={{ width: 200 }}
              allowClear
            />
            <DatePicker.RangePicker
              placeholder={["Start", "End"]}
              allowEmpty={[true, true]}
              value={[filters.from ? dayjs(filters.from) : null, filters.to ? dayjs(filters.to) : null]}
              onChange={(range) =>
                setFilters({
                  ...filters,
                  from: range?.[0] ? range[0].format("YYYY-MM-DD") : "",
                  to: range?.[1] ? range[1].format("YYYY-MM-DD") : "",
                })
              }
              format="MMM D, YYYY"
              style={{ width: 280 }}
              allowClear
            />
            <Select
              placeholder="Direction"
              value={filters.direction || undefined}
              onChange={(value) => setFilters({ ...filters, direction: value || "" })}
              style={{ width: 120 }}
              options={directions.map(d => ({ label: directionMap[d] || d, value: d }))}
              allowClear
            />
            {(filters.station || filters.from || filters.to || filters.direction) && (
              <a
                onClick={() => setFilters({ station: "", from: "", to: "", direction: "" })}
                style={{ color: token.colorPrimary, cursor: "pointer", fontSize: 14 }}
              >
                Clear all
              </a>
            )}
          </div>
          <Table
            columns={columns}
            dataSource={filteredData.map((item, idx) => ({ ...item, key: idx }))}
            locale={{
              emptyText: "No data",
            }}
            // The table still sorts and slices the rows; TablePager below replaces its controls.
            pagination={{
              current: currentPage,
              pageSize,
              position: ["none"],
              onChange: setCurrentPage,
            }}
            size="middle"
            style={{ marginTop: 0, padding: "0 16px" }}
            rowClassName={(_, index) => index % 2 === 0 ? "" : ""}
            onRow={() => ({
              style: {
                cursor: "pointer",
              },
              onMouseEnter(e) {
                (e.currentTarget as HTMLElement).style.backgroundColor = token.colorFillAlter;
              },
              onMouseLeave(e) {
                (e.currentTarget as HTMLElement).style.backgroundColor = "";
              },
            })}
          />
          <TablePager
            page={currentPage}
            pageSize={pageSize}
            total={filteredData.length}
            rowCount={Math.min(pageSize, filteredData.length - (currentPage - 1) * pageSize)}
            noun="alarms"
            loading={loading}
            onPrevious={() => goToPage(currentPage - 1)}
            onNext={() => goToPage(currentPage + 1)}
            onJump={goToPage}
            onPageSizeChange={(size) => {
              setCurrentPage(1);
              setPageSize(size);
            }}
          />
        </div>
      </Spin>
    </PageContainer>
  );
}
