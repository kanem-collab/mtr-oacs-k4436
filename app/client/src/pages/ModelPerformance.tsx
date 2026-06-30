import { PageContainer } from "@ant-design/pro-components";
import {
  Alert,
  Card,
  Col,
  Empty,
  Progress,
  Row,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { fetchModelPerformance, type ModelPerformance } from "../api";
import { StatCard } from "../components/StatCard";
import { humanLabelColor, modelLabelColor } from "../constants";

function ConfusionCell({
  label,
  value,
  bg,
  color,
}: {
  label: string;
  value: number;
  bg: string;
  color: string;
}) {
  return (
    <div className="confusion-cell" style={{ background: bg, color }}>
      <div style={{ fontSize: 12, fontWeight: 500, opacity: 0.85 }}>{label}</div>
      <div style={{ fontSize: 28 }}>{value}</div>
    </div>
  );
}

export function ModelPerformancePage() {
  const [perf, setPerf] = useState<ModelPerformance | null>(null);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  useEffect(() => {
    fetchModelPerformance()
      .then(setPerf)
      .finally(() => setLoading(false));
  }, []);

  const c = perf?.confusion;
  const fmtPct = (v: number | null | undefined) =>
    v === null || v === undefined ? "—" : `${(v * 100).toFixed(1)}%`;

  return (
    <PageContainer
      header={{
        title: "Model Performance",
        breadcrumb: { items: [{ title: "OACS" }, { title: "Model Performance" }] },
      }}
      content="Predictions come from the MiniCPM-V arc detector (minicpm-v-4.6-arc-v1). TP/FP/FN/TN, precision, recall and F1 are computed only by comparing the VLM's arc Yes/No predictions against human labels — they are never assigned by hand."
    >
      {!loading && !perf?.has_ground_truth && (
        <Alert
          style={{ marginBottom: 16 }}
          type="info"
          showIcon
          message="No human-labelled ground truth yet"
          description="Confusion matrix and F1 below are placeholders. Once reviewers verify events (arc-positive = 'True Arc'), the demo recomputes TP/FP/FN/TN by comparing the VLM's arc 'Yes' predictions against confirmed labels, excluding 'Uncertain'."
        />
      )}

      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} lg={6}>
          <StatCard
            label="F1 score (arc detection)"
            value={loading ? "" : fmtPct(perf?.f1)}
            suffix={perf ? `target ${(perf.target_f1 * 100).toFixed(0)}%` : ""}
            loading={loading}
            accent="#1677FF"
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <StatCard label="Precision" value={loading ? "" : fmtPct(perf?.precision)} loading={loading} />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <StatCard label="Recall" value={loading ? "" : fmtPct(perf?.recall)} loading={loading} />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <StatCard
            label="Evaluated samples"
            value={loading ? "" : perf?.evaluated}
            suffix={perf ? `${perf.excluded_uncertain} uncertain excluded` : ""}
            loading={loading}
          />
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={10}>
          <Card title="Confusion matrix" size="small">
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              Positive = arc present (human "True Arc" vs VLM arc "Yes")
            </Typography.Text>
            <Row gutter={[10, 10]} style={{ marginTop: 12 }}>
              <Col span={12}>
                <ConfusionCell label="True Positive" value={c?.tp ?? 0} bg="#f6ffed" color="#389e0d" />
              </Col>
              <Col span={12}>
                <ConfusionCell label="False Positive" value={c?.fp ?? 0} bg="#fff7e6" color="#d46b08" />
              </Col>
              <Col span={12}>
                <ConfusionCell label="False Negative" value={c?.fn ?? 0} bg="#fff1f0" color="#cf1322" />
              </Col>
              <Col span={12}>
                <ConfusionCell label="True Negative" value={c?.tn ?? 0} bg="#e6f4ff" color="#0958d9" />
              </Col>
            </Row>
          </Card>
        </Col>

        <Col xs={24} lg={14}>
          <Card title="Human-labelled samples by class" size="small">
            {perf && perf.label_counts.length > 0 ? (
              <Table
                size="small"
                pagination={false}
                rowKey="name"
                dataSource={perf.label_counts}
                columns={[
                  {
                    title: "Class",
                    dataIndex: "name",
                    render: (n: string) => <Tag color={humanLabelColor(n)}>{n}</Tag>,
                  },
                  { title: "Count", dataIndex: "value", width: 120 },
                ]}
              />
            ) : (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="No labelled samples yet."
              />
            )}
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={10}>
          <Card title="Retraining readiness" size="small">
            {perf && (
              <>
                <div style={{ marginBottom: 16 }}>
                  <Typography.Text type="secondary">
                    Labelled samples ({perf.readiness.labelled_total}/
                    {perf.readiness.target_min_labels})
                  </Typography.Text>
                  <Progress
                    percent={Math.round(perf.readiness.progress_labels * 100)}
                    status={perf.readiness.progress_labels >= 1 ? "success" : "active"}
                  />
                </div>
                <div style={{ marginBottom: 16 }}>
                  <Typography.Text type="secondary">
                    Arc positives ({perf.readiness.positives_total}/
                    {perf.readiness.target_min_positives})
                  </Typography.Text>
                  <Progress
                    percent={Math.round(perf.readiness.progress_positives * 100)}
                    status={perf.readiness.progress_positives >= 1 ? "success" : "active"}
                  />
                </div>
                <Statistic
                  title="Status"
                  valueRender={() =>
                    perf.readiness.ready ? (
                      <Tag color="success">Ready to retrain</Tag>
                    ) : (
                      <Tag color="processing">Collecting labels</Tag>
                    )
                  }
                />
              </>
            )}
          </Card>
        </Col>

        <Col xs={24} lg={14}>
          <Card
            title="Model / human disagreements"
            size="small"
            extra={
              <Typography.Text type="secondary">
                {perf?.disagreements.length ?? 0} shown
              </Typography.Text>
            }
          >
            {perf && perf.disagreements.length > 0 ? (
              <Table
                size="small"
                rowKey="event_id"
                pagination={{ pageSize: 8 }}
                dataSource={perf.disagreements}
                onRow={(r) => ({
                  onClick: () => navigate(`/verify/${r.event_id}`),
                  style: { cursor: "pointer" },
                })}
                columns={[
                  { title: "Event", dataIndex: "event_id", width: 90 },
                  {
                    title: "Context",
                    dataIndex: "context_label",
                    render: (v: string) => <Tag>{v}</Tag>,
                  },
                  {
                    title: "Model",
                    dataIndex: "model_label",
                    render: (v: string) => <Tag color={modelLabelColor(v)}>{v}</Tag>,
                  },
                  {
                    title: "Human",
                    dataIndex: "human_label",
                    render: (v: string) => <Tag color={humanLabelColor(v)}>{v}</Tag>,
                  },
                ]}
              />
            ) : (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="No disagreements yet — label some events to compare."
              />
            )}
          </Card>
        </Col>
      </Row>
    </PageContainer>
  );
}
