import {
  CloudDownloadOutlined,
  ExportOutlined,
  ReloadOutlined,
  WarningOutlined,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import {
  App,
  Button,
  Card,
  Col,
  Divider,
  List,
  Row,
  Space,
  Table,
  Tag,
  Typography,
} from "antd";
import { useEffect, useState } from "react";
import {
  exportUrl,
  fetchActivity,
  fetchIssues,
  rescan,
} from "../api";

const EXPORTS = [
  {
    name: "arc_segments.jsonl",
    title: "Arc segments (JSONL)",
    desc: "All temporal arc ranges — primary dataset for per-frame / temporal model training.",
  },
  {
    name: "true_arc_clips.csv",
    title: "True-arc clips (CSV)",
    desc: "Events labelled 'True Arc'. Use filter for any-segment or labelled-no-arc.",
    filters: [
      { key: "true_arc", label: "True Arc only" },
      { key: "any_segment", label: "Any arc segment" },
      { key: "labelled_no_arc", label: "Labelled, no arc" },
    ],
  },
  {
    name: "human_labels.csv",
    title: "Human labels (CSV)",
    desc: "Clip-level verification labels with reviewer + arc-duration summary.",
  },
  {
    name: "training_manifest.jsonl",
    title: "Training manifest (JSONL)",
    desc: "Clip + segment manifest for later model experiments.",
  },
  {
    name: "equipment_detections.jsonl",
    title: "OHL equipment detections (JSONL)",
    desc: "Raw section-insulator frame boxes plus smoothed left/right detection ranges.",
  },
  {
    name: "equipment_detection_segments.csv",
    title: "OHL detection segments (CSV)",
    desc: "Flattened event/side/start/end summary for demo review and reporting.",
  },
];

export function AdminPage() {
  const { message } = App.useApp();
  const [issues, setIssues] = useState<Record<string, string>[]>([]);
  const [activity, setActivity] = useState<
    { ts: string; actor: string; action: string; event_id?: string; detail?: string }[]
  >([]);
  const [rescanning, setRescanning] = useState(false);

  const loadActivity = () => fetchActivity().then((r) => setActivity(r.entries));

  useEffect(() => {
    fetchIssues().then((r) => setIssues(r.rows));
    loadActivity();
  }, []);

  const doRescan = async () => {
    setRescanning(true);
    try {
      const res = await rescan();
      message.success(`Rescan complete — ${res.events} events. ${res.output}`);
      fetchIssues().then((r) => setIssues(r.rows));
      loadActivity();
    } catch {
      message.error("Rescan failed");
    } finally {
      setRescanning(false);
    }
  };

  const download = (name: string, filter?: string) => {
    window.open(exportUrl(name, filter), "_blank");
    setTimeout(loadActivity, 600);
  };

  return (
    <PageContainer
      header={{
        title: "Admin",
        breadcrumb: { items: [{ title: "OACS" }, { title: "Admin" }] },
      }}
      content="Demo administration: rebuild the catalog from raw media, inspect bad-media reports, export labelled datasets, and review the activity log."
    >
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}>
          <Card
            size="small"
            title={
              <Space>
                <ReloadOutlined /> Dataset import / rescan
              </Space>
            }
          >
            <Typography.Paragraph type="secondary">
              Re-scans <Typography.Text code>data/raw/OneDrive_1_25-6-2026</Typography.Text>,
              regroups events, and rebuilds the catalog and media-issue report. The raw tree is
              treated as read-only source material.
            </Typography.Paragraph>
            <Button
              type="primary"
              icon={<ReloadOutlined />}
              loading={rescanning}
              onClick={doRescan}
            >
              Rescan & rebuild catalog
            </Button>
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card
            size="small"
            title={
              <Space>
                <ExportOutlined /> Exports
              </Space>
            }
          >
            <List
              size="small"
              dataSource={EXPORTS}
              renderItem={(ex) => (
                <List.Item
                  actions={[
                    ...(ex.filters
                      ? ex.filters.map((f) => (
                          <Button
                            key={f.key}
                            size="small"
                            onClick={() => download(ex.name, f.key)}
                          >
                            {f.label}
                          </Button>
                        ))
                      : [
                          <Button
                            key="dl"
                            size="small"
                            icon={<CloudDownloadOutlined />}
                            onClick={() => download(ex.name)}
                          >
                            Download
                          </Button>,
                        ]),
                  ]}
                >
                  <List.Item.Meta
                    title={ex.title}
                    description={
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        {ex.desc}
                      </Typography.Text>
                    }
                  />
                </List.Item>
              )}
            />
          </Card>
        </Col>
      </Row>

      <Divider />

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}>
          <Card
            size="small"
            title={
              <Space>
                <WarningOutlined style={{ color: "#faad14" }} /> Media issues ({issues.length})
              </Space>
            }
          >
            <Table
              size="small"
              rowKey={(r) => `${r.event_id}-${r.issue_type}-${r.side}-${r.ext}`}
              dataSource={issues}
              pagination={{ pageSize: 8 }}
              columns={[
                { title: "Event", dataIndex: "event_id", width: 90 },
                {
                  title: "Issue",
                  dataIndex: "issue_type",
                  render: (v: string) => (
                    <Tag color={v === "zero_byte" ? "red" : v === "missing_file" ? "orange" : "default"}>
                      {v}
                    </Tag>
                  ),
                },
                { title: "Side", dataIndex: "side", width: 70 },
                { title: "Ext", dataIndex: "ext", width: 60 },
              ]}
            />
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card
            size="small"
            title="Activity log"
            extra={
              <Button size="small" icon={<ReloadOutlined />} onClick={loadActivity}>
                Refresh
              </Button>
            }
          >
            {activity.length === 0 ? (
              <Typography.Text type="secondary">No activity yet.</Typography.Text>
            ) : (
              <List
                size="small"
                dataSource={activity}
                pagination={{ pageSize: 8 }}
                renderItem={(a) => (
                  <List.Item>
                    <Space direction="vertical" size={0} style={{ width: "100%" }}>
                      <Space>
                        <Tag color="blue">{a.action}</Tag>
                        {a.event_id && <Typography.Text strong>{a.event_id}</Typography.Text>}
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          {new Date(a.ts).toLocaleString()}
                        </Typography.Text>
                      </Space>
                      {a.detail && (
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          {a.actor} · {a.detail}
                        </Typography.Text>
                      )}
                    </Space>
                  </List.Item>
                )}
              />
            )}
          </Card>
        </Col>
      </Row>
    </PageContainer>
  );
}
