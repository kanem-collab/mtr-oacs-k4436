import {
  AlertOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  DatabaseOutlined,
  FieldTimeOutlined,
  FilterOutlined,
  ThunderboltOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import { Alert, Button, Card, Col, Empty, Row, Tag } from "antd";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip as RTooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchStats, type Stats } from "../api";
import { UploadDemoMediaModal } from "../components/UploadDemoMediaModal";
import { StatCard } from "../components/StatCard";
import { useThemeMode } from "../main";
import { chartColors } from "../theme";

export function Dashboard() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploadOpen, setUploadOpen] = useState(false);
  const navigate = useNavigate();
  const { dark } = useThemeMode();

  const loadStats = () => {
    setLoading(true);
    fetchStats()
      .then(setStats)
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadStats();
  }, []);

  const cardStyle = {
    borderColor: dark ? "#303030" : "#F0F0F0",
  };

  const verifiedPct = stats
    ? Math.round((stats.verified_events / Math.max(1, stats.total_events)) * 100)
    : 0;

  return (
    <PageContainer
      header={{
        title: "Dashboard",
        breadcrumb: { items: [{ title: "OACS" }, { title: "Dashboard" }] },
        extra: [
          <Button
            key="upload"
            type="primary"
            icon={<UploadOutlined />}
            onClick={() => setUploadOpen(true)}
          >
            Upload demo media
          </Button>,
        ],
      }}
      content="OPMS alarm volume, media completeness, verification progress, and labelled arc-footage discovery for the demo dataset."
    >
      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} lg={6}>
          <StatCard
            label="Total imported events"
            value={loading ? "" : stats?.total_events.toLocaleString()}
            loading={loading}
            icon={<DatabaseOutlined />}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <StatCard
            label="Complete media events"
            value={loading ? "" : stats?.complete_events.toLocaleString()}
            suffix={stats ? `/ ${stats.incomplete_events} incomplete` : ""}
            loading={loading}
            icon={<CheckCircleOutlined />}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <StatCard
            label="Verified events"
            value={loading ? "" : stats?.verified_events.toLocaleString()}
            suffix={`${verifiedPct}%`}
            loading={loading}
            icon={<ClockCircleOutlined />}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <StatCard
            label="Confirmed true-arc clips"
            value={loading ? "" : stats?.true_arc_events.toLocaleString()}
            loading={loading}
            accent="#FF4D4F"
            icon={<ThunderboltOutlined />}
          />
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} sm={12} lg={6}>
          <StatCard
            label="Labelled arc footage"
            value={loading ? "" : stats?.arc_footage_seconds.toFixed(1)}
            suffix="seconds"
            loading={loading}
            icon={<FieldTimeOutlined />}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <StatCard
            label="OPMS raw alarms"
            value={loading ? "" : stats?.raw_alarms.toLocaleString()}
            loading={loading}
            icon={<AlertOutlined />}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <StatCard
            label="AI-filtered candidates"
            value={loading ? "" : stats?.ai_filtered_candidates.toLocaleString()}
            suffix={
              stats
                ? `${Math.round(
                    (1 - stats.ai_filtered_candidates / Math.max(1, stats.raw_alarms)) * 100,
                  )}% filtered`
                : ""
            }
            loading={loading}
            accent="#1677FF"
            icon={<FilterOutlined />}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <StatCard
            label="Clips with arc segments"
            value={loading ? "" : stats?.events_with_segments.toLocaleString()}
            loading={loading}
            icon={<ThunderboltOutlined />}
          />
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} sm={12} lg={8}>
          <StatCard
            label="OHL detector analyzed"
            value={loading ? "" : stats?.equipment_analyzed_events.toLocaleString()}
            suffix="events"
            loading={loading}
            accent="#52C41A"
            icon={<CheckCircleOutlined />}
          />
        </Col>
        <Col xs={24} sm={12} lg={8}>
          <StatCard
            label="Equipment detected"
            value={loading ? "" : stats?.equipment_detected_events.toLocaleString()}
            suffix="events"
            loading={loading}
            accent="#52C41A"
            icon={<DatabaseOutlined />}
          />
        </Col>
        <Col xs={24} sm={12} lg={8}>
          <StatCard
            label="OHL detection segments"
            value={loading ? "" : stats?.equipment_detection_segments.toLocaleString()}
            loading={loading}
            accent="#52C41A"
            icon={<FieldTimeOutlined />}
          />
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={14}>
          <Card title="Event trend by month" size="small" style={cardStyle}>
            <ResponsiveContainer width="100%" height={280}>
              <AreaChart data={stats?.trend ?? []}>
                <defs>
                  <linearGradient id="g1" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#1677FF" stopOpacity={0.5} />
                    <stop offset="95%" stopColor="#1677FF" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke={dark ? "#303030" : "#f0f0f0"} />
                <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <RTooltip />
                <Area
                  type="monotone"
                  dataKey="count"
                  stroke="#1677FF"
                  fill="url(#g1)"
                  strokeWidth={2}
                  name="Events"
                  isAnimationActive={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card title="Events by context" size="small" style={cardStyle}>
            <ResponsiveContainer width="100%" height={280}>
              <PieChart>
                <Pie
                  data={stats?.by_context ?? []}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={60}
                  outerRadius={100}
                  paddingAngle={2}
                  isAnimationActive={false}
                  label={(e: any) => e.name}
                >
                  {(stats?.by_context ?? []).map((_, i) => (
                    <Cell key={i} fill={chartColors[i % chartColors.length]} />
                  ))}
                </Pie>
                <Legend />
                <RTooltip />
              </PieChart>
            </ResponsiveContainer>
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={12}>
          <Card title="Raw OPMS alarms vs AI-filtered candidates" size="small" style={cardStyle}>
            <ResponsiveContainer width="100%" height={260}>
              <BarChart
                data={[
                  { name: "Raw alarms", value: stats?.raw_alarms ?? 0 },
                  { name: "AI candidates", value: stats?.ai_filtered_candidates ?? 0 },
                ]}
              >
                <CartesianGrid strokeDasharray="3 3" stroke={dark ? "#303030" : "#f0f0f0"} />
                <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <RTooltip />
                <Bar dataKey="value" radius={[6, 6, 0, 0]} isAnimationActive={false}>
                  <Cell fill="#bfbfbf" />
                  <Cell fill="#1677FF" />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
            <Alert
              style={{ marginTop: 8 }}
              type="info"
              showIcon
              message="The demo classifier surfaces a conservative candidate set. These are decision-support flags, not confirmed arcs."
            />
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="Human labels by context" size="small" style={cardStyle}>
            {stats && stats.human_label_counts.length > 0 ? (
              <>
                <div style={{ marginBottom: 12 }}>
                  {stats.human_label_counts.map((p) => (
                    <Tag key={p.name} color="blue" style={{ marginBottom: 6 }}>
                      {p.name}: {p.value}
                    </Tag>
                  ))}
                </div>
                <ResponsiveContainer width="100%" height={200}>
                  <BarChart data={stats.verified_by_context}>
                    <CartesianGrid strokeDasharray="3 3" stroke={dark ? "#303030" : "#f0f0f0"} />
                    <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                    <YAxis tick={{ fontSize: 12 }} />
                    <RTooltip />
                    <Bar dataKey="value" fill="#52C41A" radius={[6, 6, 0, 0]} name="Verified" isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </>
            ) : (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="No human labels yet. Verify events in the Alarm Queue to populate this view."
                style={{ padding: "40px 0" }}
              />
            )}
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col span={24}>
          <Card title="Suspected false-positive categories" size="small" style={cardStyle}>
            {stats && stats.fp_categories.length > 0 ? (
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={stats.fp_categories} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" stroke={dark ? "#303030" : "#f0f0f0"} />
                  <XAxis type="number" tick={{ fontSize: 12 }} />
                  <YAxis dataKey="name" type="category" width={160} tick={{ fontSize: 12 }} />
                  <RTooltip />
                  <Bar dataKey="value" fill="#1677FF" radius={[0, 6, 6, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="False-positive categories appear once reviewers assign false-positive labels."
                style={{ padding: "32px 0" }}
              />
            )}
          </Card>
        </Col>
      </Row>

      <UploadDemoMediaModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onImported={(eventIds) => {
          loadStats();
          if (eventIds[0]) navigate(`/verify/${eventIds[0]}`);
        }}
      />
    </PageContainer>
  );
}
