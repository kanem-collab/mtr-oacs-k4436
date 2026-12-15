import {
  CloudDownloadOutlined,
  ExperimentOutlined,
  ExportOutlined,
  LinkOutlined,
  ReloadOutlined,
  ThunderboltFilled,
  WarningOutlined,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import {
  App,
  Button,
  Card,
  Checkbox,
  Col,
  Divider,
  InputNumber,
  List,
  Progress,
  Radio,
  Row,
  Space,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  exportUrl,
  fetchActivity,
  fetchAlarmQueueStaging,
  fetchBatchAiStatus,
  fetchIssues,
  fetchRetrainStatus,
  importAlarmQueueStaging,
  patchAlarmQueueStaging,
  rescan,
  startBatchAiDetection,
  runRetrainNow,
  updateRetrainSchedule,
  type AlarmQueueStagingBatch,
  type AlarmQueueStagingRow,
  type BatchAiJobStatus,
  type RetrainSchedule,
  type RetrainStatus,
} from "../api";
import { sparkTierColor } from "../constants";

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
    name: "spark_predictions.jsonl",
    title: "Spark predictions (JSONL)",
    desc: "Per-event spark tier, segments, and frame metadata from the detection worker.",
  },
  {
    name: "equipment_detection_segments.csv",
    title: "OHL detection segments (CSV)",
    desc: "Flattened event/side/start/end summary for demo review and reporting.",
  },
];

function formatActivityDetail(detail: unknown): string {
  if (detail == null || detail === "") return "";
  if (typeof detail === "string") return detail;
  if (typeof detail === "object") {
    const o = detail as Record<string, unknown>;
    if (typeof o.detection_id === "string" && o.verdict != null) {
      return `${o.detection_id} ${String(o.side)} ${o.start_ms}-${o.end_ms} → ${o.verdict}`;
    }
    try {
      return JSON.stringify(detail);
    } catch {
      return String(detail);
    }
  }
  return String(detail);
}

function stagingStatusTag(status: string) {
  if (status === "done") return <Tag color="success">done</Tag>;
  if (status === "error") return <Tag color="error">error</Tag>;
  if (status === "skipped") return <Tag>skipped</Tag>;
  return <Tag color="processing">pending</Tag>;
}

export function AdminPage() {
  const { message } = App.useApp();
  const [issues, setIssues] = useState<Record<string, string>[]>([]);
  const [activity, setActivity] = useState<
    { ts: string; actor: string; action: string; event_id?: string; detail?: unknown }[]
  >([]);
  const [rescanning, setRescanning] = useState(false);

  const [batchClipLimit, setBatchClipLimit] = useState(200);
  const [batchJob, setBatchJob] = useState<BatchAiJobStatus | null>(null);
  const [staging, setStaging] = useState<AlarmQueueStagingBatch | null>(null);
  const [importMode, setImportMode] = useState<"merge" | "replace">("merge");
  const [batchStarting, setBatchStarting] = useState(false);
  const [importing, setImporting] = useState(false);
  const batchPollRef = useRef<number | null>(null);

  const [retrain, setRetrain] = useState<RetrainStatus | null>(null);
  const [scheduleDraft, setScheduleDraft] = useState<RetrainSchedule | null>(null);
  const [retrainBusy, setRetrainBusy] = useState(false);
  const retrainPollRef = useRef<number | null>(null);

  const loadActivity = () => fetchActivity().then((r) => setActivity(r.entries));

  const loadStaging = useCallback(async (batchId: string) => {
    try {
      setStaging(await fetchAlarmQueueStaging(batchId));
    } catch {
      /* batch may still be writing */
    }
  }, []);

  const stopBatchPoll = useCallback(() => {
    if (batchPollRef.current != null) {
      window.clearInterval(batchPollRef.current);
      batchPollRef.current = null;
    }
  }, []);

  const pollBatchJob = useCallback(() => {
    stopBatchPoll();
    batchPollRef.current = window.setInterval(async () => {
      try {
        const status = await fetchBatchAiStatus();
        setBatchJob(status);
        if (status.batch_id) void loadStaging(status.batch_id);
        if (!status.running) {
          stopBatchPoll();
          if (status.batch_id) void loadStaging(status.batch_id);
          loadActivity();
        }
      } catch {
        /* keep polling */
      }
    }, 2000);
  }, [loadStaging, stopBatchPoll]);

  const stopRetrainPoll = useCallback(() => {
    if (retrainPollRef.current != null) {
      window.clearInterval(retrainPollRef.current);
      retrainPollRef.current = null;
    }
  }, []);

  const pollRetrain = useCallback(() => {
    stopRetrainPoll();
    retrainPollRef.current = window.setInterval(async () => {
      try {
        const status = await fetchRetrainStatus();
        setRetrain(status);
        setScheduleDraft(status.schedule);
        if (!status.job.running) {
          stopRetrainPoll();
          loadActivity();
        }
      } catch {
        /* keep polling */
      }
    }, 5000);
  }, [stopRetrainPoll, loadActivity]);

  const loadRetrain = useCallback(async () => {
    try {
      const status = await fetchRetrainStatus();
      setRetrain(status);
      setScheduleDraft(status.schedule);
      return status;
    } catch {
      /* server route may be unavailable during rollout */
      return null;
    }
  }, []);

  useEffect(() => {
    fetchIssues().then((r) => setIssues(r.rows));
    loadActivity();
    fetchBatchAiStatus()
      .then((status) => {
        setBatchJob(status);
        if (status.batch_id) void loadStaging(status.batch_id);
        if (status.running) pollBatchJob();
      })
      .catch(() => {});
    void loadRetrain().then((status) => {
      if (status?.job.running) pollRetrain();
    });
    return () => {
      stopBatchPoll();
      stopRetrainPoll();
    };
  }, [loadRetrain, loadStaging, pollBatchJob, pollRetrain, stopBatchPoll, stopRetrainPoll]);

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

  const runBatchAi = async () => {
    setBatchStarting(true);
    try {
      const res = await startBatchAiDetection({
        spark: true,
        equipment: true,
        vlm: false,
        reanalyze: false,
        limit: batchClipLimit > 0 ? batchClipLimit : undefined,
      });
      message.success(`Batch AI detection started (${res.total} catalog events)`);
      pollBatchJob();
      const status = await fetchBatchAiStatus();
      setBatchJob(status);
      if (res.batch_id) void loadStaging(res.batch_id);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "Batch AI detection failed to start");
    } finally {
      setBatchStarting(false);
    }
  };

  const setRowSelection = async (rows: AlarmQueueStagingRow[], selected: boolean) => {
    if (!staging) return;
    const selections = rows.map((row) => ({ event_id: row.event_id, selected }));
    try {
      setStaging(await patchAlarmQueueStaging(staging.batch_id, selections));
    } catch {
      message.error("Could not update import selection");
    }
  };

  const importStagedQueue = async () => {
    if (!staging) return;
    setImporting(true);
    try {
      const res = await importAlarmQueueStaging(staging.batch_id, importMode);
      message.success(
        `Imported ${res.imported_count} event(s) — alarm queue now ${res.queue_size} row(s)`,
      );
      setStaging(await fetchAlarmQueueStaging(staging.batch_id));
      loadActivity();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "Import failed");
    } finally {
      setImporting(false);
    }
  };

  const saveRetrainSchedule = async () => {
    if (!scheduleDraft) return;
    setRetrainBusy(true);
    try {
      setRetrain(
        await updateRetrainSchedule({
          ...scheduleDraft,
          enabled: false,
          run_when_ready: false,
        }),
      );
      message.success("Retrain schedule saved");
    } catch {
      message.error("Could not save retrain schedule");
    } finally {
      setRetrainBusy(false);
    }
  };

  const kickRetrain = async () => {
    setRetrainBusy(true);
    try {
      await runRetrainNow();
      message.success("Retrain job started");
      pollRetrain();
      await loadRetrain();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "Could not start retrain");
    } finally {
      setRetrainBusy(false);
    }
  };

  const stagingColumns: ColumnsType<AlarmQueueStagingRow> = [
    { title: "Event", dataIndex: "event_id", width: 90 },
    {
      title: "AI label",
      dataIndex: "ai_label",
      render: (label: string, row) => (
        <Tag color={sparkTierColor(row.spark_peak_tier ?? label)}>{label}</Tag>
      ),
    },
    {
      title: "Conf.",
      width: 72,
      render: (_, row) => {
        const conf = row.spark_peak_conf;
        return conf == null ? "—" : `${(conf * 100).toFixed(0)}%`;
      },
    },
    {
      title: "Spark",
      dataIndex: "spark_status",
      width: 72,
      render: (v: string) => stagingStatusTag(v),
    },
    {
      title: "OHL",
      dataIndex: "equipment_status",
      width: 64,
      render: (v: string) => stagingStatusTag(v),
    },
    {
      title: "VLM",
      dataIndex: "vlm_status",
      width: 64,
      render: (v: string) => stagingStatusTag(v),
    },
    {
      title: "Import",
      width: 72,
      align: "center",
      render: (_, row) => (
        <Checkbox
          checked={row.selected_for_import}
          onChange={(e) => void setRowSelection([row], e.target.checked)}
        />
      ),
    },
  ];

  const batchPercent = batchJob?.total
    ? Math.round((batchJob.processed / batchJob.total) * 100)
    : 0;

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

      <Row gutter={[16, 16]} align="stretch">
        <Col xs={24} lg={12}>
          <Card
            size="small"
            style={{ height: "100%" }}
            title={
              <Space>
                <ThunderboltFilled /> Batch AI detection
              </Space>
            }
          >
            <Space wrap style={{ marginBottom: 12, width: "100%" }} align="center">
              <Typography.Text type="secondary">Clip limit</Typography.Text>
              <InputNumber
                min={1}
                max={5000}
                value={batchClipLimit}
                onChange={(v) => {
                  if (typeof v === "number" && v > 0) setBatchClipLimit(v);
                }}
                style={{ width: 88 }}
              />
              <Button
                type="primary"
                loading={batchStarting || batchJob?.running}
                disabled={batchJob?.running}
                onClick={() => void runBatchAi()}
              >
                Run batch
              </Button>
            </Space>
            {batchJob && (batchJob.running || batchJob.finished_at) && (
              <div style={{ marginTop: 12 }}>
                <Space direction="vertical" style={{ width: "100%" }} size={4}>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    {batchJob.running
                      ? `Processing ${batchJob.processed}/${batchJob.total}`
                      : `Finished ${batchJob.processed}/${batchJob.total}`}
                    {batchJob.current_event_id ? ` · ${batchJob.current_event_id}` : ""}
                    {batchJob.batch_id ? ` · batch ${batchJob.batch_id}` : ""}
                  </Typography.Text>
                  <Progress
                    percent={batchPercent}
                    size="small"
                    status={batchJob.error ? "exception" : batchJob.running ? "active" : "success"}
                  />
                  {batchJob.error && (
                    <Typography.Text type="danger" style={{ fontSize: 12 }}>
                      {batchJob.error}
                    </Typography.Text>
                  )}
                </Space>
              </div>
            )}
            {staging && staging.rows.length > 0 && (
              <>
                <Divider style={{ margin: "12px 0" }} />
                <Space wrap style={{ marginBottom: 8 }}>
                  <Typography.Text strong>Staged events</Typography.Text>
                  <Tag color={staging.status === "imported" ? "success" : "blue"}>
                    {staging.status}
                  </Tag>
                  <Button
                    size="small"
                    onClick={() =>
                      void setRowSelection(
                        staging.rows.filter((r) => r.spark_peak_tier),
                        true,
                      )
                    }
                  >
                    Select all alerts
                  </Button>
                  <Button
                    size="small"
                    onClick={() => void setRowSelection(staging.rows, false)}
                  >
                    Select none
                  </Button>
                </Space>
                <Table
                  size="small"
                  rowKey="event_id"
                  dataSource={staging.rows}
                  columns={stagingColumns}
                  pagination={{ pageSize: 6 }}
                  scroll={{ x: "max-content" }}
                />
                <Space wrap style={{ marginTop: 12 }}>
                  <Radio.Group
                    value={importMode}
                    onChange={(e) => setImportMode(e.target.value)}
                    optionType="button"
                    size="small"
                    options={[
                      { label: "Merge queue", value: "merge" },
                      { label: "Replace queue", value: "replace" },
                    ]}
                  />
                  <Button
                    type="primary"
                    loading={importing}
                    disabled={staging.status === "imported"}
                    onClick={() => void importStagedQueue()}
                  >
                    Import to alarm queue
                  </Button>
                  <Link to="/queue">
                    <Button size="small" icon={<LinkOutlined />}>
                      Open alarm queue
                    </Button>
                  </Link>
                </Space>
              </>
            )}
          </Card>
        </Col>

        <Col xs={24} lg={12}>
          <Card
            size="small"
            style={{ height: "100%" }}
            title={
              <Space>
                <ExperimentOutlined /> AI retraining
              </Space>
            }
          >
            {retrain?.mtr_demo && (
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "6.5rem 1fr",
                  gap: "8px 12px",
                  alignItems: "center",
                  marginBottom: 16,
                }}
              >
                <Typography.Text style={{ fontSize: 12 }}>Total</Typography.Text>
                <Progress
                  style={{ margin: 0 }}
                  percent={Math.round(
                    ((retrain.mtr_demo.spark_labeled + retrain.mtr_demo.fp_labeled) /
                      Math.max(
                        1,
                        retrain.min_verified_labels ?? scheduleDraft?.min_verified_labels ?? 200,
                      )) *
                      100,
                  )}
                  size="small"
                  format={(pct) => {
                    const n = retrain.mtr_demo.spark_labeled + retrain.mtr_demo.fp_labeled;
                    const cap =
                      retrain.min_verified_labels ?? scheduleDraft?.min_verified_labels ?? 200;
                    return `${n}/${cap} (${pct ?? 0}%)`;
                  }}
                />
                <Typography.Text style={{ fontSize: 12 }}>Spark</Typography.Text>
                <Progress
                  style={{ margin: 0 }}
                  percent={Math.round(retrain.mtr_demo.progress_spark * 100)}
                  size="small"
                  format={(pct) =>
                    `${retrain.mtr_demo.spark_labeled}/${retrain.mtr_demo.target_spark} (${pct ?? 0}%)`
                  }
                />
                <Typography.Text style={{ fontSize: 12 }}>False +ve</Typography.Text>
                <Progress
                  style={{ margin: 0 }}
                  percent={Math.round(retrain.mtr_demo.progress_fp * 100)}
                  size="small"
                  status="active"
                  format={(pct) =>
                    `${retrain.mtr_demo.fp_labeled}/${retrain.mtr_demo.target_fp} (${pct ?? 0}%)`
                  }
                />
                {(retrain.queued_incorrect_count > 0 || retrain.mtr_demo.tasks_open > 0) && (
                  <>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      Other
                    </Typography.Text>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      {retrain.queued_incorrect_count > 0
                        ? `${retrain.queued_incorrect_count} flagged incorrect`
                        : ""}
                      {retrain.queued_incorrect_count > 0 && retrain.mtr_demo.tasks_open > 0
                        ? " · "
                        : ""}
                      {retrain.mtr_demo.tasks_open > 0
                        ? `${retrain.mtr_demo.tasks_open} open in MTR_demo`
                        : ""}
                    </Typography.Text>
                  </>
                )}
              </div>
            )}
            {scheduleDraft && (
              <Space wrap style={{ width: "100%", marginBottom: 12 }} align="center">
                <Typography.Text type="secondary">Every</Typography.Text>
                <InputNumber
                  min={1}
                  max={365}
                  style={{ width: 64 }}
                  value={scheduleDraft.interval_days}
                  onChange={(v) =>
                    setScheduleDraft((s) =>
                      s && typeof v === "number" ? { ...s, interval_days: v } : s,
                    )
                  }
                />
                <Typography.Text type="secondary">days</Typography.Text>
                <Typography.Text type="secondary">Min verified</Typography.Text>
                <InputNumber
                  min={2}
                  max={10000}
                  style={{ width: 72 }}
                  value={scheduleDraft.min_verified_labels}
                  onChange={(v) =>
                    setScheduleDraft((s) =>
                      s && typeof v === "number" ? { ...s, min_verified_labels: v } : s,
                    )
                  }
                />
                <Button size="small" loading={retrainBusy} onClick={() => void saveRetrainSchedule()}>
                  Save
                </Button>
              </Space>
            )}
            <Button
              type="primary"
              block
              loading={retrainBusy || retrain?.job.running}
              disabled={retrain?.job.running}
              onClick={() => void kickRetrain()}
              style={{ marginBottom: retrain?.job ? 12 : 0 }}
            >
              Retrain AI now
            </Button>
            {retrain?.job && (
              <Card size="small" style={{ marginTop: 12 }} type="inner">
                <Space direction="vertical" size={4} style={{ width: "100%" }}>
                  <Space>
                    <Tag color={retrain.job.running ? "processing" : "default"}>
                      {retrain.job.running ? "running" : "idle"}
                    </Tag>
                    {retrain.job.triggered_by && (
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        via {retrain.job.triggered_by}
                      </Typography.Text>
                    )}
                  </Space>
                  {retrain.job.finished_at && (
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      Last finished {new Date(retrain.job.finished_at).toLocaleString()}
                    </Typography.Text>
                  )}
                  {retrain.job.error && (
                    <Typography.Text type="danger" style={{ fontSize: 12 }}>
                      {retrain.job.error}
                    </Typography.Text>
                  )}
                  {retrain.job.log_tail && (
                    <Typography.Paragraph
                      code
                      style={{
                        fontSize: 11,
                        maxHeight: 120,
                        overflow: "auto",
                        whiteSpace: "pre-wrap",
                        marginBottom: 0,
                      }}
                    >
                      {retrain.job.log_tail}
                    </Typography.Paragraph>
                  )}
                </Space>
              </Card>
            )}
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
                      {a.detail != null && a.detail !== "" && (
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          {a.actor} · {formatActivityDetail(a.detail)}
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
