import { PageContainer } from "@ant-design/pro-components";
import { Button, Space, Table, Spin, message, Breadcrumb, Select, Input } from "antd";
import { DownloadOutlined } from "@ant-design/icons";
import { useEffect, useState, useMemo } from "react";
import { Link } from "react-router-dom";
import { BACKEND_ORIGIN } from "../api";

interface TrendData {
  month: string;
  station: string;
  next_station: string | null;
  track: string | null;
  chainage: number | null;
  speed: number | null;
  occurred_at: string;
}

export function StationTrendsPage() {
  const [data, setData] = useState<TrendData[]>([]);
  const [loading, setLoading] = useState(true);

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

    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `station-trends-${new Date().toISOString().split("T")[0]}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const directionMap: Record<string, string> = {
    "UP": "Up",
    "DN": "Down",
  };

  const [filters, setFilters] = useState({ station: "", month: "", direction: "" });

  const filteredData = useMemo(() => {
    return data.filter(item => {
      if (filters.station && !item.station?.toLowerCase().includes(filters.station.toLowerCase())) return false;
      if (filters.month && item.month !== filters.month) return false;
      if (filters.direction && item.track !== filters.direction) return false;
      return true;
    });
  }, [data, filters]);

  const stations = useMemo(() => [...new Set(data.map(d => d.station).filter(Boolean))].sort(), [data]);
  const months = useMemo(() => [...new Set(data.map(d => d.month))].sort().reverse(), [data]);
  const directions = useMemo(() => [...new Set(data.map(d => d.track).filter(Boolean))], [data]);

  const columns = [
    {
      title: "Month",
      dataIndex: "month",
      key: "month",
      width: 120,
      sorter: (a: TrendData, b: TrendData) => a.month.localeCompare(b.month)
    },
    {
      title: "Station",
      dataIndex: "station",
      key: "station",
      width: 150,
      sorter: (a: TrendData, b: TrendData) => (a.station || "").localeCompare(b.station || "")
    },
    {
      title: "Next Station",
      dataIndex: "next_station",
      key: "next_station",
      width: 150,
      render: (val: string | null) => val || "—",
      sorter: (a: TrendData, b: TrendData) => (a.next_station || "").localeCompare(b.next_station || "")
    },
    {
      title: "Direction",
      dataIndex: "track",
      key: "track",
      width: 100,
      render: (val: string | null) => val ? (directionMap[val] || val) : "—",
      sorter: (a: TrendData, b: TrendData) => (a.track || "").localeCompare(b.track || "")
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
        <Button type="primary" icon={<DownloadOutlined />} onClick={exportCSV} disabled={loading || filteredData.length === 0}>
          Export CSV
        </Button>
      </div>
      <p style={{ fontSize: 14, color: "rgba(0,0,0,0.65)", margin: 0, marginBottom: 24 }}>
        Monthly alarm counts by station with location details (station, next station, direction, chainage, speed)
      </p>

      <Spin spinning={loading}>
        <div style={{
          border: "1px solid #f0f0f0",
          borderRadius: 8,
          overflow: "hidden",
          backgroundColor: "#fafafa",
          boxShadow: "0 1px 2px 0 rgba(0, 0, 0, 0.03), 0 1px 6px -1px rgba(0, 0, 0, 0.02), 0 2px 4px 0 rgba(0, 0, 0, 0.02)"
        }}>
          <style>{`
            .station-trends-table .ant-pagination {
              justify-content: flex-end;
              padding: 6px 16px;
              margin: 0;
            }
            .station-trends-table .ant-pagination-options {
              margin-left: auto;
            }
          `}</style>
          <div style={{ padding: 16, borderBottom: "1px solid #f0f0f0", display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center", backgroundColor: "#fff" }}>
            <Input
              placeholder="Search station..."
              value={filters.station}
              onChange={(e) => setFilters({ ...filters, station: e.target.value })}
              style={{ width: 200 }}
              allowClear
            />
            <Select
              placeholder="Month"
              value={filters.month || undefined}
              onChange={(value) => setFilters({ ...filters, month: value || "" })}
              style={{ width: 150 }}
              options={months.map(m => ({ label: m, value: m }))}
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
            {(filters.station || filters.month || filters.direction) && (
              <a
                onClick={() => setFilters({ station: "", month: "", direction: "" })}
                style={{ color: "#1890ff", cursor: "pointer", fontSize: 14 }}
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
              pageSize: 20,
              showSizeChanger: true,
              pageSizeOptions: ["10", "20", "50"],
              showTotal: false,
              showQuickJumper: false,
              itemRender: (page, type, originalElement) => {
                if (type === "prev" || type === "next") {
                  return originalElement;
                }
                return null;
              },
            }}
            size="middle"
            style={{ marginTop: 0, backgroundColor: "#fff", padding: "0 16px" }}
            rowClassName={(_, index) => index % 2 === 0 ? "" : ""}
            onRow={() => ({
              style: {
                cursor: "pointer",
              },
              onMouseEnter(e) {
                (e.currentTarget as HTMLElement).style.backgroundColor = "#fafafa";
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
