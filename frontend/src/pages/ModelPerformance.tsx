import { DownOutlined, ReloadOutlined } from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Divider,
  Empty,
  Progress,
  Row,
  Select,
  Skeleton,
  Statistic,
  Table,
  Tabs,
  Tag,
  Tooltip,
  Typography,
} from "antd";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHead } from "../components/ListPage";
import {
  fetchHeldOutMetrics,
  fetchLiveMetrics,
  fetchModelPerformance,
  type ClassMetric,
  type HeldOutMetrics,
  type LiveMetrics,
  type ModelPerformance,
  type RightWrong,
} from "../api";
import { StatCard } from "../components/StatCard";
import { GROUP_LABEL, PerClassChart, RightWrongChart } from "./modelPerformanceCharts";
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

const REASON_LABEL: Record<string, string> = {
  wrong_box: "Box needs adjusting",
  wrong_class: "Wrong class (change or clear)",
  false_positive: "False positive (remove box, no label)",
};

const pct = (v: number) => `${(v * 100).toFixed(0)}%`;

function lowSampleNote(rows: RightWrong[], min = 10) {
  const small = rows.filter((r) => r.right + r.wrong < min).map((r) => GROUP_LABEL[r.group]);
  return small.length ? `Small sample (under ${min}): ${small.join(", ")}` : null;
}

function classColumns(target: number) {
  return [
    { title: "Class", dataIndex: "name", render: (n: string) => <span style={{ fontWeight: 500 }}>{n}</span> },
    {
      title: "Training images",
      dataIndex: "train_images",
      width: 360,
      align: "center" as const,
      sorter: (a: ClassMetric, b: ClassMetric) => a.train_images - b.train_images,
      sortDirections: ["ascend" as const, "descend" as const],
      render: (n: number) => (
        <div style={{ display: "flex", alignItems: "center", gap: 12, maxWidth: 320, margin: "0 auto" }}>
          <Progress
            percent={Math.min(100, (n / target) * 100)}
            showInfo={false}
            size="small"
            strokeColor="#91caff"
            style={{ margin: 0, flex: 1 }}
          />
          <span style={{ width: 72, textAlign: "right", fontVariantNumeric: "tabular-nums" }}>
            {n} <span style={{ color: "#8c8c8c" }}>/ {target}</span>
          </span>
        </div>
      ),
    },
    {
      title: "Precision",
      dataIndex: "precision",
      width: 150,
      align: "center" as const,
      sorter: (a: ClassMetric, b: ClassMetric) => a.precision - b.precision,
      sortDirections: ["ascend" as const, "descend" as const],
      render: (v: number) => pct(v),
    },
    {
      title: "Recall",
      dataIndex: "recall",
      width: 150,
      align: "center" as const,
      sorter: (a: ClassMetric, b: ClassMetric) => a.recall - b.recall,
      sortDirections: ["ascend" as const, "descend" as const],
      render: (v: number) => pct(v),
    },
    {
      title: "F1",
      dataIndex: "f1",
      width: 150,
      align: "center" as const,
      sorter: (a: ClassMetric, b: ClassMetric) => a.f1 - b.f1,
      sortDirections: ["ascend" as const, "descend" as const],
      render: (v: number) => <strong style={{ color: "#1677ff" }}>{pct(v)}</strong>,
    },
  ];
}

function Figure({ label, value, accent }: { label: string; value: string; accent?: boolean }) {
  return (
    <div>
      <div className="kdf-stat-value" style={{ fontSize: 52, lineHeight: 1.1, ...(accent ? { color: "#1677FF" } : {}) }}>
        {value}
      </div>
      <div className="kdf-stat-label" style={{ marginTop: 4 }}>{label}</div>
    </div>
  );
}

function SummaryCard({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <Card size="small" style={{ height: "100%" }}>
      <div style={{ fontWeight: 600, fontSize: 14 }}>{title}</div>
      <div style={{ fontSize: 12, color: "#8c8c8c", minHeight: 18 }}>{note ?? "\u00A0"}</div>
      <div style={{ display: "flex", gap: 40, flexWrap: "wrap", paddingTop: 24 }}>{children}</div>
    </Card>
  );
}

function ClassGroup({ group, rows, target, first }: { group: "spark" | "equipment"; rows: ClassMetric[]; target: number; first: boolean }) {
  const [open, setOpen] = useState(true);
  if (!rows.length) return null;
  return (
    <div style={{ marginTop: first ? 0 : 20 }}>
      <div
        className="mp-group-heading mp-group-toggle"
        role="button"
        tabIndex={0}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && setOpen((o) => !o)}
      >
        <DownOutlined className={`mp-group-chevron${open ? "" : " is-collapsed"}`} />
        <span className="mp-group-title">{GROUP_LABEL[group]} classes</span>
        <Tag style={{ marginInlineEnd: 0 }}>{rows.length}</Tag>
      </div>
      {open && (
        <Table
          size="small"
          pagination={false}
          rowKey="name"
          dataSource={rows}
          columns={classColumns(target)}
          className="mp-detail-table"
          style={{ marginTop: 10 }}
        />
      )}
    </div>
  );
}

/** The held-out results, and which version of them is shown. */
function useHeldOut() {
  const [data, setData] = useState<HeldOutMetrics | null | "error">(null);
  const [id, setId] = useState<string>();
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    fetchHeldOutMetrics(id)
      .then((found) => current && setData(found))
      .catch(() => current && setData("error"));
    return () => {
      current = false;
    };
  }, [id, attempt]);

  const retry = () => {
    setData(null);
    setAttempt((n) => n + 1);
  };
  return { data, id, setId, retry };
}

function VersionSelect({ data, id, setId }: ReturnType<typeof useHeldOut>) {
  if (!data || data === "error" || !data.result) return null;
  return (
    <Select
      aria-label="Model version"
      style={{ width: 320 }}
      value={id ?? data.result.id}
      onChange={setId}
      options={data.versions.map((v) => ({
        value: v.id,
        label: `${v.model_name} ${v.model_version} · ${new Date(v.created_at).toLocaleDateString()}`,
      }))}
    />
  );
}

function HeldOutTab({ data, retry }: ReturnType<typeof useHeldOut>) {
  if (data === "error") {
    return (
      <Alert
        type="error"
        showIcon
        message="Could not load held-out metrics"
        action={
          <Button size="small" icon={<ReloadOutlined />} onClick={retry}>
            Try again
          </Button>
        }
      />
    );
  }
  if (!data) return <Skeleton active paragraph={{ rows: 8 }} />;
  const d = data.result;
  if (!d) {
    return (
      <Alert
        type="info"
        showIcon
        message="No test results yet"
        description="Results appear here when the AI service sends how a model version did on the held-out test set."
      />
    );
  }
  const totalRight = d.right_wrong.reduce((a, r) => a + r.right, 0);
  const total = d.right_wrong.reduce((a, r) => a + r.right + r.wrong, 0);
  // By class when the result has the counts, with false alarms (no class) as their own bar.
  const byClass = d.per_class.every((c) => c.right != null && c.wrong != null)
    ? [
        ...d.per_class.map((c) => ({ group: c.group, name: c.name, right: c.right!, wrong: c.wrong! })),
        ...d.right_wrong.filter((r) => r.group === "no_spark"),
      ]
    : d.right_wrong;
  return (
    <>
      <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
        {[
          { title: "Overall test accuracy", note: `${totalRight} of ${total} test clips correct`, label: "Correct", value: total ? pct(totalRight / total) : "—" },
          { title: "Spark detection", note: "Normal spark, Spark, Excessive spark", label: "F1 score", value: pct(d.spark_f1), accent: true },
          { title: "Spark detection", note: "Normal spark, Spark, Excessive spark", label: "mAP50", value: pct(d.spark_map50) },
          { title: "Equipment detection", note: "Section insulator, Phase break", label: "F1 score", value: pct(d.ohl_f1), accent: true },
          { title: "Equipment detection", note: "Section insulator, Phase break", label: "mAP50", value: pct(d.ohl_map50) },
        ].map((m, k) => (
          <Col key={k} xs={24} sm={12} lg={{ flex: "1 1 0" }}>
            <SummaryCard title={m.title} note={m.note}>
              <Figure label={m.label} value={m.value} accent={m.accent} />
            </SummaryCard>
          </Col>
        ))}
      </Row>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={14}>
          <Card title="Precision, recall and F1 by class" size="small" style={{ height: "100%" }}>
            <PerClassChart rows={d.per_class} />
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card title="Right vs wrong on the test set" size="small" style={{ height: "100%" }}>
            <RightWrongChart rows={byClass} height={d.per_class.length * 54 + 50} barSize={22} />
          </Card>
        </Col>
      </Row>

      <Card title="Per-class detail" size="small" style={{ marginTop: 16 }}>
        {(["spark", "equipment"] as const).map((g, i) => (
          <ClassGroup key={g} group={g} rows={d.per_class.filter((c) => c.group === g)} target={d.target_images_per_class} first={i === 0} />
        ))}
        <Typography.Text type="secondary" style={{ display: "block", marginTop: 14, fontSize: 12 }}>
          Training images are shown against the {d.target_images_per_class} per class the AI team needs. Scores should rise as labelling continues.
        </Typography.Text>
      </Card>
    </>
  );
}

function LiveSampleSection({ d }: { d: LiveMetrics | null | "error" }) {
  if (d === "error") return <Alert type="error" showIcon style={{ marginBottom: 16 }} message="Could not load live metrics" />;
  if (!d) return <Skeleton active paragraph={{ rows: 6 }} />;
  const right = d.right_wrong.reduce((a, r) => a + r.right, 0);
  const wrong = d.right_wrong.reduce((a, r) => a + r.wrong, 0);
  const total = right + wrong;
  const note = lowSampleNote(d.right_wrong);
  return (
    <>
      {total === 0 && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message="No reviewed detections yet"
          description="These figures fill in as reviewers mark the model's detections Correct or Incorrect."
        />
      )}
      <Row gutter={[16, 16]}>
        {[
          { title: "Reviewed detections", note: "Marked Correct or Incorrect", label: "Detections", value: String(d.reviewed_detections) },
          { title: "Marked correct", note: "Reviewer agreed with the model", label: "Right", value: String(right) },
          { title: "Marked incorrect", note: "Reviewer disagreed with the model", label: "Wrong", value: String(wrong) },
          { title: "Overall accuracy", note: "Right out of all reviewed", label: "Correct", value: total ? pct(right / total) : "—", accent: true },
        ].map((m) => (
          <Col key={m.title} xs={24} sm={12} lg={6}>
            <SummaryCard title={m.title} note={m.note}>
              <Figure label={m.label} value={m.value} accent={m.accent} />
            </SummaryCard>
          </Col>
        ))}
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16, marginBottom: 16 }}>
        <Col xs={24} lg={14}>
          <Card title="Right vs wrong by class" size="small" style={{ height: "100%" }}>
            <RightWrongChart rows={d.by_class} height={d.by_class.length * 40 + 50} barSize={22} />
            {note && (
              <Typography.Text type="secondary" style={{ display: "block", marginTop: 10, fontSize: 12 }}>
                {note}
              </Typography.Text>
            )}
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card title="Why detections were marked incorrect" size="small">
            <Table
              className="mp-detail-table"
              size="small"
              pagination={false}
              rowKey="reason"
              dataSource={d.incorrect_reasons}
              locale={{ emptyText: "No reasons yet" }}
              columns={[
                { title: "Reason", dataIndex: "reason", render: (r: string) => REASON_LABEL[r] ?? r },
                { title: "Count", dataIndex: "count", width: 80, align: "right" as const },
              ]}
            />
          </Card>
        </Col>
      </Row>
    </>
  );
}

export function ModelPerformancePage() {
  const [perf, setPerf] = useState<ModelPerformance | null>(null);
  const [loading, setLoading] = useState(true);
  const [live, setLive] = useState<LiveMetrics | null | "error">(null);
  const navigate = useNavigate();
  const heldOut = useHeldOut();
  const [tab, setTab] = useState("live");

  useEffect(() => {
    fetchModelPerformance()
      .then(setPerf)
      .finally(() => setLoading(false));
    fetchLiveMetrics().then(setLive).catch(() => setLive("error"));
  }, []);

  const c = perf?.confusion;
  const fmtPct = (v: number | null | undefined) =>
    v === null || v === undefined ? "—" : `${(v * 100).toFixed(1)}%`;

  return (
    <PageContainer className="mp-page" pageHeaderRender={false}>
      <PageHead
        title="Model Performance"
        lede="Model quality is reported from two sources: a fixed held-out test set that the model has never been trained on, and live detections verified by human reviewers."
      />
      <Tabs
        activeKey={tab}
        onChange={setTab}
        tabBarExtraContent={tab === "heldout" && <VersionSelect {...heldOut} />}
        items={[
          {
            key: "heldout",
            label: "Held-out test set",
            children: <HeldOutTab {...heldOut} />,
          },
          {
            key: "live",
            label: "Live (human-verified)",
            children: (
              <>
                <LiveSampleSection d={live} />
                {(perf?.evaluated ?? 0) > 0 && (
                  <>
      {!loading && !perf?.has_ground_truth && (
        <Alert
          style={{ marginBottom: 16 }}
          type="info"
          showIcon
          message="No human-labelled ground truth yet"
          description="Confusion matrix and F1 below are placeholders. Once reviewers verify events (arc-positive = 'True Arc'), the demo recomputes TP/FP/FN/TN by comparing AI spark 'Yes' predictions against confirmed labels, excluding 'Uncertain'."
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
              Positive = arc present (human "True Arc" vs AI spark "Yes")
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
                  </>
                )}
              </>
            ),
          },
        ]}
      />
    </PageContainer>
  );
}
