import { PageContainer } from "@ant-design/pro-components";
import { Button, Space, Table, Spin, message, Breadcrumb, Select, Input, DatePicker, Dropdown, theme } from "antd";
import { DownOutlined, DownloadOutlined, FilePdfOutlined, LeftOutlined, RightOutlined } from "@ant-design/icons";
import { useEffect, useRef, useState, useMemo } from "react";
import { Link } from "react-router-dom";
import dayjs from "dayjs";
import { BACKEND_ORIGIN } from "../api";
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

  const [filters, setFilters] = useState<{ station: string; from: string; to: string; direction: string }>({
    station: "",
    from: "",
    to: "",
    direction: "",
  });
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);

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
      <Breadcrumb style={{ marginBottom: 16 }}>
        <Breadcrumb.Item><Link to="/">OACS</Link></Breadcrumb.Item>
        <Breadcrumb.Item>Station Trends</Breadcrumb.Item>
      </Breadcrumb>

      <div style={{ marginBottom: 24, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h1 style={{ fontSize: 20, fontWeight: 600, margin: 0 }}>Station Alarm Trends</h1>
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
      </div>
      <p style={{ fontSize: 14, color: token.colorTextSecondary, margin: 0, marginBottom: 24 }}>
        Monthly alarm counts by station with location details (station, next station, direction, chainage, speed)
      </p>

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
        <div style={{
          border: `1px solid ${token.colorBorderSecondary}`,
          borderRadius: 8,
          overflow: "hidden",
          backgroundColor: token.colorBgContainer,
          boxShadow: "0 1px 2px 0 rgba(0, 0, 0, 0.03), 0 1px 6px -1px rgba(0, 0, 0, 0.02), 0 2px 4px 0 rgba(0, 0, 0, 0.02)"
        }}>
          <style>{`
            .station-trends-table .ant-table-pagination.ant-pagination {
              display: flex !important;
              align-items: center !important;
              margin: 0 !important;
              padding: 6px 0 !important;
              border-top: 1px solid ${token.colorBorderSecondary};
            }
            .station-trends-table .ant-pagination-total-text {
              order: 1;
              flex: 1;
              margin: 0 !important;
              height: auto !important;
              line-height: 1 !important;
              font-size: 13px;
              color: ${token.colorTextSecondary};
            }
            .station-trends-table .ant-pagination-options {
              order: 2;
              margin: 0 8px 0 0 !important;
            }
            .station-trends-table .ant-pagination-options .ant-select-selector {
              border-color: transparent !important;
              background: transparent !important;
              box-shadow: none !important;
              height: 24px !important;
              padding: 0 4px !important;
              align-items: center;
            }
            .station-trends-table .ant-pagination-options .ant-select-selection-item {
              line-height: 22px !important;
              font-size: 13px;
            }
            .station-trends-table .ant-pagination-prev,
            .station-trends-table .ant-pagination-next {
              min-width: 0 !important;
              height: 24px !important;
              line-height: 24px !important;
              margin: 0 0 0 6px !important;
            }
            .station-trends-table .ant-pagination-prev { order: 3; }
            .station-trends-table .ant-pagination-next { order: 4; }
            .station-trends-table .ant-pagination-item,
            .station-trends-table .ant-pagination-jump-prev,
            .station-trends-table .ant-pagination-jump-next {
              display: none !important;
            }
            .station-trends-table .trend-page-btn {
              width: 24px;
              height: 24px;
              padding: 0;
              display: inline-flex;
              align-items: center;
              justify-content: center;
              border: 1px solid ${token.colorBorder};
              border-radius: 6px;
              background: ${token.colorBgContainer};
              color: ${token.colorTextSecondary};
              font-size: 10px;
              cursor: pointer;
              transition: border-color .2s, color .2s;
            }
            .station-trends-table .trend-page-btn:hover:not(:disabled) {
              border-color: ${token.colorPrimary};
              color: ${token.colorPrimary};
            }
            .station-trends-table .trend-page-btn:disabled {
              background: ${token.colorBgContainerDisabled};
              color: ${token.colorTextDisabled};
              cursor: not-allowed;
            }
          `}</style>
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
            className="station-trends-table"
            columns={columns}
            dataSource={filteredData.map((item, idx) => ({ ...item, key: idx }))}
            locale={{
              emptyText: "No data",
            }}
            pagination={{
              current: currentPage,
              pageSize,
              showSizeChanger: {
                showSearch: false,
                placement: "bottomLeft",
                dropdownAlign: { overflow: { adjustY: false } },
                popupMatchSelectWidth: false,
                getPopupContainer: () => document.body,
              },
              pageSizeOptions: ["10", "20", "50", "100"],
              showTotal: () => `Page ${currentPage}`,
              showQuickJumper: false,
              locale: { items_per_page: "rows" },
              onChange: (page, size) => {
                setCurrentPage(size !== pageSize ? 1 : page);
                setPageSize(size);
              },
              itemRender: (_, type) => {
                if (type === "prev") return <button type="button" className="trend-page-btn"><LeftOutlined /></button>;
                if (type === "next") return <button type="button" className="trend-page-btn"><RightOutlined /></button>;
                return null;
              },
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
        </div>
      </Spin>
    </PageContainer>
  );
}
