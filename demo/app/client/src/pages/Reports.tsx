import {
  AlertOutlined,
  DownloadOutlined,
  EnvironmentOutlined,
  FilePdfOutlined,
  LineChartOutlined,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import {
  Alert,
  Button,
  Card,
  Col,
  DatePicker,
  Progress,
  Row,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import dayjs from "dayjs";
import { useEffect, useMemo, useState } from "react";
import {
  fetchStationTrend,
  stationReportUrl,
  type StationTrend,
  type StationTrendRow,
} from "../api";
import { StatCard } from "../components/StatCard";
import { StationTrendChart } from "../components/StationTrendChart";
import { useThemeMode } from "../main";


const monthLabel = (m: string) => dayjs(`${m}-01`).format("MMMM YYYY");

function Change({ pct }: { pct: number | null }) {
  if (pct === null) return <Typography.Text type="secondary">—</Typography.Text>;
  // More alarms is worse: rises are red, falls are green.
  const color = pct > 0 ? "#CF1322" : pct < 0 ? "#389E0D" : undefined;
  return (
    <Typography.Text style={{ color }}>
      {pct > 0 ? "+" : ""}
      {pct}%
    </Typography.Text>
  );
}

export function ReportsPage() {
  const { dark } = useThemeMode();
  const [month, setMonth] = useState<string | null>(null);
  const [line, setLine] = useState<string | null>(null);
  const [view, setView] = useState<"daily" | "monthly">("daily");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [trend, setTrend] = useState<StationTrend | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPage(1);
    setLoading(true);
    setError(null);
    fetchStationTrend(month, line)
      .then((t) => {
        setTrend(t);
        if (!month) setMonth(t.month);
      })
      .catch((e) => setError(String(e?.message ?? e)))
      .finally(() => setLoading(false));
  }, [month, line]);

  const monthsWithData = useMemo(() => new Set(trend?.months.map((m) => m.month)), [trend]);

  const columns: ColumnsType<StationTrendRow> = [
    {
      title: "Station",
      dataIndex: "station_label",
      key: "station",
      fixed: "left",
      width: 200,
      render: (label: string, r) => (
        <span>
          <Typography.Text strong>{label}</Typography.Text>
          {r.station && r.station !== label && (
            <Typography.Text type="secondary" style={{ display: "block", fontSize: 12 }}>
              {r.station}
            </Typography.Text>
          )}
        </span>
      ),
    },
    {
      title: "This month",
      dataIndex: "total",
      key: "total",
      align: "right",
      width: 110,
      sorter: (a, b) => a.total - b.total,
      defaultSortOrder: "descend",
      render: (n: number) => <Typography.Text strong>{n.toLocaleString()}</Typography.Text>,
    },
    {
      title: "Last month",
      dataIndex: "prev_total",
      key: "prev_total",
      align: "right",
      width: 110,
      sorter: (a, b) => a.prev_total - b.prev_total,
      render: (n: number) => n.toLocaleString(),
    },
    {
      title: "Change",
      dataIndex: "change_pct",
      key: "change_pct",
      align: "right",
      width: 90,
      sorter: (a, b) => (a.change_pct ?? -Infinity) - (b.change_pct ?? -Infinity),
      render: (p: number | null) => <Change pct={p} />,
    },
    {
      title: "Share",
      dataIndex: "share_pct",
      key: "share_pct",
      width: 150,
      render: (p: number) => <Progress percent={p} size="small" format={(v) => `${v}%`} />,
    },
    {
      title: "Serious",
      dataIndex: "serious",
      key: "serious",
      align: "right",
      width: 90,
      sorter: (a, b) => a.serious - b.serious,
      render: (n: number) => (n ? <Tag color="red">{n.toLocaleString()}</Tag> : 0),
    },
    {
      title: "General",
      dataIndex: "general",
      key: "general",
      align: "right",
      width: 90,
      sorter: (a, b) => a.general - b.general,
      render: (n: number) => n.toLocaleString(),
    },
    {
      title: "Up / Down",
      key: "track",
      align: "right",
      width: 110,
      render: (_, r) => `${r.up.toLocaleString()} / ${r.down.toLocaleString()}`,
    },
    {
      title: "Avg arc",
      dataIndex: "avg_arc_ms",
      key: "avg_arc_ms",
      align: "right",
      width: 95,
      sorter: (a, b) => (a.avg_arc_ms ?? 0) - (b.avg_arc_ms ?? 0),
      render: (v: number | null) => (v === null ? "—" : `${v} ms`),
    },
    {
      title: "Avg speed",
      dataIndex: "avg_speed_kmh",
      key: "avg_speed_kmh",
      align: "right",
      width: 105,
      render: (v: number | null) => (v === null ? "—" : `${v} km/h`),
    },
    {
      title: "Most alarms towards",
      dataIndex: "top_section",
      key: "top_section",
      width: 190,
      render: (v: string | null) => v ?? <Typography.Text type="secondary">—</Typography.Text>,
    },
  ];

  const t = trend;
  const noPrev = t && t.totals.prev_total === 0;

  return (
    <PageContainer
      header={{
        title: "Reports",
        breadcrumb: { items: [{ title: "OACS" }, { title: "Reports" }] },
        extra: [
          <Button
            key="csv"
            icon={<DownloadOutlined />}
            href={t ? stationReportUrl("csv", t.month, line) : undefined}
            disabled={!t}
          >
            Export CSV
          </Button>,
          <Button
            key="pdf"
            type="primary"
            icon={<FilePdfOutlined />}
            href={t ? stationReportUrl("pdf", t.month, line) : undefined}
            disabled={!t}
          >
            Export PDF
          </Button>,
        ],
      }}
      content="Alarms per station for one month, compared with the month before. Export the same figures as a CSV or a printable PDF."
    >
      <Card size="small" style={{ marginBottom: 16 }}>
        <Space wrap size={16}>
          <Space>
            <Typography.Text type="secondary">Month</Typography.Text>
            <DatePicker
              picker="month"
              allowClear={false}
              value={month ? dayjs(`${month}-01`) : null}
              onChange={(d) => d && setMonth(d.format("YYYY-MM"))}
              cellRender={(current, info) => {
                if (info.type !== "month") return info.originNode;
                const has = monthsWithData.has(dayjs(current).format("YYYY-MM"));
                return (
                  <div className="ant-picker-cell-inner" style={has ? { fontWeight: 600 } : undefined}>
                    {dayjs(current).format("MMM")}
                    {has ? " •" : ""}
                  </div>
                );
              }}
            />
          </Space>
          <Space>
            <Typography.Text type="secondary">Line</Typography.Text>
            <Select
              style={{ width: 180 }}
              value={line ?? "all"}
              onChange={(v) => setLine(v === "all" ? null : v)}
              options={[
                { value: "all", label: "All lines" },
                ...(t?.lines ?? []).map((l) => ({ value: l, label: t?.line_names[l] ?? l })),
              ]}
            />
          </Space>
          {t?.data_from && (
            <Typography.Text type="secondary">
              Alarm data available from {dayjs(t.data_from).format("D MMM YYYY")} to{" "}
              {dayjs(t.data_to).format("D MMM YYYY")}.
            </Typography.Text>
          )}
        </Space>
      </Card>

      {error && <Alert type="error" showIcon message="Could not load the station trend" description={error} style={{ marginBottom: 16 }} />}

      <Row gutter={[16, 16]}>
        <Col xs={24} md={6}>
          <StatCard
            label={t ? `Alarms in ${monthLabel(t.month)}` : "Alarms"}
            value={t?.totals.total.toLocaleString() ?? ""}
            suffix={t && !noPrev ? <Change pct={t.totals.change_pct} /> : undefined}
            loading={loading && !t}
            icon={<LineChartOutlined />}
          />
        </Col>
        <Col xs={24} md={6}>
          <StatCard
            label="Serious (level 1–2)"
            value={t?.totals.serious.toLocaleString() ?? ""}
            suffix={t && t.totals.total ? `${Math.round((t.totals.serious / t.totals.total) * 100)}%` : undefined}
            loading={loading && !t}
            accent="#CF1322"
            icon={<AlertOutlined />}
          />
        </Col>
        <Col xs={24} md={6}>
          <StatCard
            label="Busiest station"
            value={
              <span style={{ fontSize: 20, lineHeight: 1.3, display: "inline-block" }}>
                {t?.totals.busiest_station ?? "—"}
              </span>
            }
            suffix={t?.stations[0] ? `${t.stations[0].share_pct}%` : undefined}
            loading={loading && !t}
            icon={<EnvironmentOutlined />}
          />
        </Col>
        <Col xs={24} md={6}>
          <StatCard
            label="Stations with alarms"
            value={t?.totals.stations.toLocaleString() ?? ""}
            suffix={t ? `${t.totals.days_with_alarms} days` : undefined}
            loading={loading && !t}
            icon={<EnvironmentOutlined />}
          />
        </Col>
      </Row>

      {t && noPrev && t.totals.total > 0 && (
        <Alert
          style={{ marginTop: 16 }}
          type="info"
          showIcon
          message={`No alarm data for ${monthLabel(t.prev_month)}, so there is no month-on-month change yet.`}
        />
      )}

      <Card
        style={{ marginTop: 16 }}
        title={
          view === "daily" && t
            ? `Alarms per day — ${monthLabel(t.month)}`
            : "Alarms per month — last 12 months"
        }
        loading={loading && !t}
      >
        {t && <StationTrendChart trend={t} view={view} onViewChange={setView} dark={dark} />}
      </Card>

      <Card
        style={{ marginTop: 16 }}
        title={t ? `Alarms by station — ${monthLabel(t.month)}` : "Alarms by station"}
        styles={{ body: { padding: 0 } }}
      >
        <Table<StationTrendRow>
          rowKey={(r) => r.station || r.station_label}
          columns={columns}
          dataSource={t?.stations ?? []}
          loading={loading}
          size="middle"
          onChange={(p) => {
            setPage(p.current ?? 1);
            setPageSize(p.pageSize ?? 10);
          }}
          pagination={{
            current: page,
            pageSize,
            total: t?.stations.length ?? 0,
            showSizeChanger: true,
            showTotal: (n, range) => `${range[0]}–${range[1]} of ${n.toLocaleString()} stations`,
            style: { margin: "24px 4px 12px" },
            pageSizeOptions: [10, 20, 50, 100],
          }}
          scroll={{ x: 1340 }}
          summary={(rows) =>
            rows.length ? (
              <Table.Summary fixed>
                <Table.Summary.Row>
                  <Table.Summary.Cell index={0}>
                    <Typography.Text strong>All stations</Typography.Text>
                  </Table.Summary.Cell>
                  <Table.Summary.Cell index={1} align="right">
                    <Typography.Text strong>{t?.totals.total.toLocaleString()}</Typography.Text>
                  </Table.Summary.Cell>
                  <Table.Summary.Cell index={2} align="right">
                    {t?.totals.prev_total.toLocaleString()}
                  </Table.Summary.Cell>
                  <Table.Summary.Cell index={3} align="right">
                    <Change pct={t?.totals.change_pct ?? null} />
                  </Table.Summary.Cell>
                  <Table.Summary.Cell index={4} />
                  <Table.Summary.Cell index={5} align="right">
                    {t?.totals.serious.toLocaleString()}
                  </Table.Summary.Cell>
                  <Table.Summary.Cell index={6} align="right">
                    {t?.totals.general.toLocaleString()}
                  </Table.Summary.Cell>
                  <Table.Summary.Cell index={7} colSpan={4} />
                </Table.Summary.Row>
              </Table.Summary>
            ) : null
          }
        />
      </Card>
    </PageContainer>
  );
}
