import {
  CheckCircleOutlined,
  ClockCircleOutlined,
  DatabaseOutlined,
  ExperimentOutlined,
  ThunderboltOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import { Button, Card, Col, Row, Space, Typography } from "antd";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { fetchStats, type Stats } from "../api";
import { UploadDemoMediaModal } from "../components/UploadDemoMediaModal";
import { useCan } from "../permissions";
import { StatCard } from "../components/StatCard";

export function Dashboard() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploadOpen, setUploadOpen] = useState(false);
  const canImport = useCan("data.import");
  const navigate = useNavigate();

  const loadStats = () => {
    setLoading(true);
    fetchStats()
      .then(setStats)
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadStats();
  }, []);

  const verifiedPct = stats
    ? Math.round((stats.verified_events / Math.max(1, stats.total_events)) * 100)
    : 0;
  const aiSparkPct = stats
    ? Math.round((stats.ai_spark_analyzed_events / Math.max(1, stats.total_events)) * 100)
    : 0;
  const equipmentPct = stats
    ? Math.round((stats.equipment_analyzed_events / Math.max(1, stats.total_events)) * 100)
    : 0;
  const mediaCompletePct = stats
    ? Math.round((stats.complete_events / Math.max(1, stats.total_events)) * 100)
    : 0;

  return (
    <PageContainer
      header={{
        title: "Dashboard",
        breadcrumb: { items: [{ title: "OACS" }, { title: "Dashboard" }] },
        extra: canImport && [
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
      content="A simple snapshot of what is in the event queue and how much has been processed."
    >
      <Row gutter={[16, 16]}>
        <Col xs={24} md={8}>
          <StatCard
            label="Total events"
            value={loading ? "" : stats?.total_events.toLocaleString()}
            loading={loading}
            icon={<DatabaseOutlined />}
          />
        </Col>
        <Col xs={24} md={8}>
          <StatCard
            label="AI spark analyzed"
            value={loading ? "" : stats?.ai_spark_analyzed_events.toLocaleString()}
            suffix={`${aiSparkPct}%`}
            loading={loading}
            accent="#1677FF"
            icon={<ExperimentOutlined />}
          />
        </Col>
        <Col xs={24} md={8}>
          <StatCard
            label="OHL analyzed"
            value={loading ? "" : stats?.equipment_analyzed_events.toLocaleString()}
            suffix={`${equipmentPct}%`}
            loading={loading}
            accent="#52C41A"
            icon={<ThunderboltOutlined />}
          />
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} md={8}>
          <StatCard
            label="Verified"
            value={loading ? "" : stats?.verified_events.toLocaleString()}
            suffix={`${verifiedPct}%`}
            loading={loading}
            icon={<CheckCircleOutlined />}
          />
        </Col>
        <Col xs={24} md={8}>
          <StatCard
            label="Unverified"
            value={loading ? "" : stats?.unverified_events.toLocaleString()}
            loading={loading}
            icon={<ClockCircleOutlined />}
          />
        </Col>
        <Col xs={24} md={8}>
          <StatCard
            label="Media complete"
            value={loading ? "" : stats?.complete_events.toLocaleString()}
            suffix={`${mediaCompletePct}%`}
            loading={loading}
            icon={<DatabaseOutlined />}
          />
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24}>
          <Card>
            <Space direction="vertical" size={12}>
              <Typography.Title level={4} style={{ margin: 0 }}>
                What to do next
              </Typography.Title>
              <Typography.Text type="secondary">
                Open the queue to review events, run AI spark detection, or run OHL detection on
                selected clips.
              </Typography.Text>
              <Space wrap>
                <Button type="primary" onClick={() => navigate("/alarm-queue")}>
                  Open alarm queue
                </Button>
                {canImport && (
                  <Button icon={<UploadOutlined />} onClick={() => setUploadOpen(true)}>
                    Upload demo media
                  </Button>
                )}
              </Space>
            </Space>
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
