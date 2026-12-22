import {
  CheckCircleFilled,
  CheckOutlined,
  CopyOutlined,
  CodeOutlined,
  FolderOpenOutlined,
  DatabaseOutlined,
  FlagOutlined,
  InboxOutlined,
  DownOutlined,
  DownloadOutlined,
  TableOutlined,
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
  DatePicker,
  Divider,
  Dropdown,
  Empty,
  InputNumber,
  List,
  Popconfirm,
  Progress,
  Radio,
  Select,
  Slider,
  Row,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
  Tooltip,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import type { Dayjs } from "dayjs";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { PageHead } from "../components/ListPage";
import {
  exportUrl,
  fetchActivity,
  fetchStats,
  fetchAlarmQueueStaging,
  fetchBatchAiStatus,
  fetchIssues,
  fetchRetrainStatus,
  fetchHolding,
  scanHolding,
  setHoldingThreshold,
  releaseHoldingGroup,
  discardHoldingItem,
  type HoldingState,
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
import { ReadOnly } from "../components/ReadOnly";
import { useCan } from "../me";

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
    title: "Spark dual-head predictions (JSONL)",
    desc: "Per-event spark tier, segments, and frame metadata from the dual-head worker.",
  },
  {
    name: "equipment_detection_segments.csv",
    title: "OHL detection segments (CSV)",
    desc: "Flattened event/side/start/end summary for demo review and reporting.",
  },
];

function CopyPath({ path }: { path: string }) {
  const { message } = App.useApp();
  const [hover, setHover] = useState(false);
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(path);
      setCopied(true);
      message.success("Path copied");
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      message.error("Could not copy the path");
    }
  };
  return (
    <div
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        gap: 12,
        fontFamily: "monospace",
        fontSize: 13,
        padding: "10px 14px",
        borderRadius: 8,
        background: "#f5f7fa",
        border: `1px solid ${hover ? "#91caff" : "#e5e7eb"}`,
        marginBottom: 18,
        wordBreak: "break-all",
        transition: "border-color 0.15s",
      }}
    >
      <span>{path}</span>
      <Tooltip title={copied ? "Copied" : "Copy path"}>
        <Button
          type="text"
          size="small"
          aria-label="Copy source folder path"
          icon={copied ? <CheckOutlined style={{ color: "#52c41a" }} /> : <CopyOutlined />}
          onClick={() => void copy()}
          style={{ opacity: hover || copied ? 1 : 0, transition: "opacity 0.15s" }}
        />
      </Tooltip>
    </div>
  );
}

function stepTitle(n: number, icon: React.ReactNode, text: string) {
  return (
    <Space size={10}>
      <span
        style={{
          width: 24,
          height: 24,
          borderRadius: "50%",
          background: "#1677ff",
          color: "#fff",
          fontSize: 13,
          fontWeight: 600,
          display: "inline-grid",
          placeItems: "center",
        }}
      >
        {n}
      </span>
      {icon} {text}
    </Space>
  );
}

function activityColor(action: string): string {
  if (action.includes("incorrect")) return "red";
  if (action.includes("correct")) return "green";
  if (action.startsWith("holding")) return "gold";
  if (action.includes("retrain")) return "purple";
  if (action.includes("rescan") || action.includes("import")) return "cyan";
  return "blue";
}

function stagingStatusTag(status: string) {
  if (status === "done") return <Tag color="success">done</Tag>;
  if (status === "error") return <Tag color="error">error</Tag>;
  if (status === "skipped") return <Tag>skipped</Tag>;
  return <Tag color="processing">pending</Tag>;
}

export function AdminPage() {
  const { message } = App.useApp();
  const canRescan = useCan("demo.maintain");
  const canImport = useCan("data.import");
  const canExport = useCan("data.export");
  const canTrain = useCan("ml.train");
  const canSeeActivity = useCan("activity.view");
  const shownTabs = {
    import: canImport,
    exports: canExport,
    retrain: true,
    activity: canSeeActivity,
  } as Record<string, boolean>;
  const [stats, setStats] = useState<{ total_events?: number } | null>(null);
  const [issues, setIssues] = useState<Record<string, string>[]>([]);
  const [activity, setActivity] = useState<
    { ts: string; actor: string; action: string; event_id?: string; detail?: string }[]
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
  const [pickedClasses, setPickedClasses] = useState<string[] | null>(null);
  const [holding, setHolding] = useState<HoldingState | null>(null);
  const [actionFilter, setActionFilter] = useState<string[]>([]);
  const [dateRange, setDateRange] = useState<[Dayjs | null, Dayjs | null] | null>(null);
  const [activityPage, setActivityPage] = useState(1);
  const [activityPageSize, setActivityPageSize] = useState(10);
  const retrainPollRef = useRef<number | null>(null);

  const loadActivity = () => {
    if (canSeeActivity) void fetchActivity().then((r) => setActivity(r.entries));
  };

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
      setRetrain(await updateRetrainSchedule(scheduleDraft));
      message.success("Retrain schedule saved");
    } catch {
      message.error("Could not save retrain schedule");
    } finally {
      setRetrainBusy(false);
    }
  };

  const lastRescan = activity.find((a) => a.action === "rescan");

  const filteredActivity =
    activity.filter((a) => {
      if (actionFilter.length && !actionFilter.includes(a.action)) return false;
      const [from, to] = dateRange ?? [null, null];
      const t = new Date(a.ts).getTime();
      if (from && t < from.startOf("day").valueOf()) return false;
      if (to && t > to.endOf("day").valueOf()) return false;
      return true;
    });
  const exportActivityCsv = () => {
    const cell = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const csv = [
      "ts,actor,action,event_id,detail",
      ...filteredActivity.map((a) => [a.ts, a.actor, a.action, a.event_id, a.detail].map(cell).join(",")),
    ].join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "activity-log.csv";
    link.click();
    URL.revokeObjectURL(url);
  };

  const loadHolding = useCallback(() => fetchHolding().then(setHolding).catch(() => {}), []);

  useEffect(() => {
    void fetchStats().then((s) => setStats(s)).catch(() => {});
    void loadHolding();
  }, [loadHolding]);

  // Default selection: every class that is not yet well covered.
  const selectedClasses =
    pickedClasses ?? (retrain?.classes ?? []).filter((c) => !c.well_covered).map((c) => c.name);

  const holdingAction = async (fn: () => Promise<HoldingState & { added?: number; released?: number }>, ok: (r: any) => string) => {
    try {
      const r = await fn();
      setHolding(r);
      message.success(ok(r));
      loadActivity();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "Holding area action failed");
    }
  };

  const kickRetrain = async (smoke: boolean) => {
    if (retrain && (retrain.classes?.length ?? 0) > 0 && selectedClasses.length === 0) {
      message.warning("Pick at least one class to retrain on");
      return;
    }
    setRetrainBusy(true);
    try {
      await runRetrainNow({
        smoke,
        classes: retrain && (retrain.classes?.length ?? 0) > 0 ? selectedClasses : undefined,
      });
      message.success(smoke ? "Smoke retrain started" : "Retrain job started");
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
    <PageContainer pageHeaderRender={false}>
      <PageHead
        title="Data & Training"
        section="Admin"
        lede="Import and rescan, exports, retraining, and the activity log."
      />
      <Row gutter={[20, 20]} style={{ marginBottom: 28 }}>
        {[
          {
            label: "Events in catalog",
            value: stats?.total_events ?? "—",
            hint: "clips available for review",
            icon: <DatabaseOutlined />,
            color: "#1677ff",
          },
          {
            label: "Media issues",
            value: issues.length,
            hint: issues.length ? "files need attention" : "all media healthy",
            icon: <WarningOutlined />,
            color: issues.length ? "#fa8c16" : "#52c41a",
          },
          {
            label: "Incorrect flags queued",
            value: retrain?.queued_incorrect_count ?? 0,
            hint: "waiting for next retrain",
            icon: <FlagOutlined />,
            color: "#f5222d",
          },
          {
            label: "Held as atypical",
            value: holding?.total ?? 0,
            hint: `releases at ${holding?.threshold ?? 8} similar`,
            icon: <InboxOutlined />,
            color: "#faad14",
          },
          {
            label: "Retrain",
            value: retrain?.job.running ? "Running" : "Idle",
            hint: retrain?.job.running ? "job in progress" : "no job running",
            icon: <ExperimentOutlined />,
            color: retrain?.job.running ? "#1677ff" : "#722ed1",
          },
        ].map((s) => (
          <Col key={s.label} xs={24} sm={12} lg={8} xl={{ flex: "1 1 0" }}>
            <Card
              hoverable
              style={{ height: "100%", borderTop: `3px solid ${s.color}` }}
              styles={{ body: { padding: "22px 24px" } }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                <Typography.Text type="secondary" style={{ fontSize: 15, lineHeight: "22px" }}>
                  {s.label}
                </Typography.Text>
                <div
                  style={{
                    width: 40,
                    height: 40,
                    flex: "none",
                    borderRadius: 10,
                    display: "grid",
                    placeItems: "center",
                    fontSize: 20,
                    color: s.color,
                    background: `${s.color}18`,
                  }}
                >
                  {s.icon}
                </div>
              </div>
              <div style={{ fontSize: 38, fontWeight: 700, lineHeight: 1.15, margin: "6px 0 4px" }}>
                {s.value}
              </div>
              <Typography.Text type="secondary" style={{ fontSize: 13 }}>
                {s.hint}
              </Typography.Text>
            </Card>
          </Col>
        ))}
      </Row>

      <Tabs
        onChange={(key) => {
          if (key === "activity") loadActivity();
        }}
        items={[
          {
            key: "import",
            label: "Import & rescan",
            children: (
              <Space direction="vertical" size={20} style={{ width: "100%" }}>
                <Row gutter={[20, 20]}>
                  <Col xs={24} xl={10}>
                    <Card
                      style={{ height: "100%" }}
                      styles={{ body: { padding: 24 } }}
                      title={stepTitle(1, <FolderOpenOutlined />, "Rescan raw media")}
                    >
                      <Row gutter={12} style={{ marginBottom: 20 }}>
                        {[
                          { l: "Events in catalog", v: stats?.total_events ?? "—", c: "#1677ff" },
                          { l: "Media issues", v: issues.length, c: issues.length ? "#fa8c16" : "#52c41a" },
                        ].map((t) => (
                          <Col span={12} key={t.l}>
                            <div
                              style={{
                                padding: "14px 16px",
                                borderRadius: 10,
                                background: `${t.c}10`,
                                borderLeft: `3px solid ${t.c}`,
                              }}
                            >
                              <div style={{ fontSize: 26, fontWeight: 700, lineHeight: 1.1 }}>{t.v}</div>
                              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                                {t.l}
                              </Typography.Text>
                            </div>
                          </Col>
                        ))}
                      </Row>
                      <Typography.Text type="secondary" style={{ display: "block", marginBottom: 8 }}>
                        Source folder (read-only)
                      </Typography.Text>
                      <CopyPath path="data/raw/OneDrive_1_25-6-2026" />
                      <div style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 22 }}>
                        {[
                          "Regroups clips into events",
                          "Rebuilds the event catalog",
                          "Refreshes the media-issue report",
                        ].map((t) => (
                          <Space key={t} size={8}>
                            <CheckCircleFilled style={{ color: "#52c41a" }} />
                            <Typography.Text>{t}</Typography.Text>
                          </Space>
                        ))}
                      </div>
                      <Space size={12} wrap>
                        <Tooltip title={canRescan ? undefined : "Only a superadmin can rescan"}>
                          <Button type="primary" icon={<ReloadOutlined />} loading={rescanning} disabled={!canRescan} onClick={doRescan}>
                            Rescan & rebuild catalog
                          </Button>
                        </Tooltip>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          {lastRescan
                            ? `Last rescan ${new Date(lastRescan.ts).toLocaleString()} by ${lastRescan.actor}`
                            : "No rescan recorded yet."}
                        </Typography.Text>
                      </Space>
                    </Card>
                  </Col>

                  <Col xs={24} xl={14}>
                    <Card
                      style={{ height: "100%" }}
                      styles={{ body: { padding: 24 } }}
                      title={stepTitle(2, <ThunderboltFilled />, "Batch AI detection")}
                    >
                      <Row gutter={12} style={{ marginBottom: 20 }}>
                        {[
                          { t: "Spark dual-head", d: "Alarm tier + arc boxes", c: "#fa8c16" },
                          { t: "OHL equipment", d: "Section insulators for the verification gantt", c: "#1677ff" },
                        ].map((m) => (
                          <Col span={12} key={m.t}>
                            <div
                              style={{
                                height: "100%",
                                padding: "14px 16px",
                                borderRadius: 10,
                                border: `1px solid ${m.c}40`,
                                background: `${m.c}0d`,
                              }}
                            >
                              <Space size={8}>
                                <CheckCircleFilled style={{ color: m.c }} />
                                <Typography.Text strong>{m.t}</Typography.Text>
                              </Space>
                              <div>
                                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                                  {m.d}
                                </Typography.Text>
                              </div>
                            </div>
                          </Col>
                        ))}
                      </Row>
                      <Typography.Paragraph type="secondary" style={{ marginBottom: 20 }}>
                        Results land in <Typography.Text code>alarm_queue_staging</Typography.Text> until you
                        choose <strong>Import to alarm queue</strong>. VLM validation stays per-event on the queue
                        or verification page.
                      </Typography.Paragraph>

                      <Typography.Text type="secondary" style={{ display: "block", marginBottom: 6 }}>
                        Clip limit <span style={{ fontSize: 12 }}>(catalog order; leave high for a full scan)</span>
                      </Typography.Text>
                      <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
                        <Slider
                          min={1}
                          max={5000}
                          style={{ flex: 1, minWidth: 180, margin: "0 8px" }}
                          value={batchClipLimit}
                          onChange={(v) => setBatchClipLimit(v)}
                        />
                        <InputNumber
                          min={1}
                          max={5000}
                          value={batchClipLimit}
                          onChange={(v) => {
                            if (typeof v === "number" && v > 0) setBatchClipLimit(v);
                          }}
                          style={{ width: 110 }}
                        />
                        <Button
                          type="primary"
                          icon={<ThunderboltFilled />}
                          loading={batchStarting || batchJob?.running}
                          disabled={batchJob?.running}
                          onClick={() => void runBatchAi()}
                        >
                          Run batch AI detection
                        </Button>
                      </div>

                      {batchJob && (batchJob.running || batchJob.finished_at) && (
                        <div
                          style={{
                            marginTop: 24,
                            padding: 16,
                            borderRadius: 10,
                            background: "#fafafa",
                            border: "1px solid #f0f0f0",
                          }}
                        >
                          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
                            <Space>
                              <Typography.Text strong>
                                {batchJob.running ? "Processing" : "Finished"}
                              </Typography.Text>
                              <Tag color={batchJob.error ? "red" : batchJob.running ? "processing" : "green"} style={{ margin: 0 }}>
                                {batchJob.error ? "error" : batchJob.running ? "running" : "done"}
                              </Tag>
                            </Space>
                            <Typography.Text type="secondary">
                              {batchJob.processed} / {batchJob.total} clips
                            </Typography.Text>
                          </div>
                          <Progress
                            percent={batchPercent}
                            status={batchJob.error ? "exception" : batchJob.running ? "active" : "success"}
                          />
                          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                            {batchJob.current_event_id ? `Current ${batchJob.current_event_id}` : ""}
                            {batchJob.batch_id ? ` · batch ${batchJob.batch_id}` : ""}
                          </Typography.Text>
                          {batchJob.error && (
                            <Typography.Text type="danger" style={{ fontSize: 12, display: "block" }}>
                              {batchJob.error}
                            </Typography.Text>
                          )}
                        </div>
                      )}
                    </Card>
                  </Col>
                </Row>

                <Card
                  styles={{ body: { padding: 24 } }}
                  title={stepTitle(3, <InboxOutlined />, "Review & import to alarm queue")}
                  extra={staging && staging.rows.length > 0 ? <Tag color={staging.status === "imported" ? "success" : "blue"}>{staging.status}</Tag> : null}
                >
                  {staging && staging.rows.length > 0 ? (
                    <>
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
                  pagination={{ pageSize: 8 }}
                  scroll={{ x: 720 }}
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
                  <Link to="/alarm-queue">
                    <Button size="small" icon={<LinkOutlined />}>
                      Open alarm queue
                    </Button>
                  </Link>
                </Space>
                    </>
                  ) : (
                    <Empty
                      image={Empty.PRESENTED_IMAGE_SIMPLE}
                      description="Nothing staged yet. Run batch AI detection to preview events before importing them."
                    />
                  )}
                </Card>

          <Card
            styles={{ body: { padding: issues.length === 0 ? "16px 24px" : 24 } }}
            title={
              <Space>
                <WarningOutlined style={{ color: issues.length ? "#faad14" : "#52c41a" }} /> Media issues
                <Tag color={issues.length ? "orange" : "green"}>{issues.length}</Tag>
              </Space>
            }
          >
            {issues.length === 0 ? (
              <Typography.Text type="secondary">
                No media issues found in the last scan — every clip has its video and images.
              </Typography.Text>
            ) : (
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
            )}
          </Card>
              </Space>
            ),
          },
          {
            key: "exports",
            label: "Exports",
            children: (
          <Row gutter={[20, 20]}>
            {EXPORTS.map((ex) => {
              const isCsv = ex.name.endsWith(".csv");
              const accent = isCsv ? "#1677ff" : "#722ed1";
              return (
                <Col key={ex.name} xs={24} md={12} xl={8}>
                  <Card
                    hoverable
                    style={{ height: "100%" }}
                    styles={{
                      body: {
                        padding: 24,
                        height: "100%",
                        display: "flex",
                        flexDirection: "column",
                        gap: 16,
                      },
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                      <div
                        style={{
                          width: 48,
                          height: 48,
                          borderRadius: 12,
                          display: "grid",
                          placeItems: "center",
                          fontSize: 22,
                          color: accent,
                          background: `${accent}14`,
                        }}
                      >
                        {isCsv ? <TableOutlined /> : <CodeOutlined />}
                      </div>
                      <Tag color={isCsv ? "blue" : "purple"} style={{ margin: 0 }}>
                        {isCsv ? "CSV" : "JSONL"}
                      </Tag>
                    </div>
                    <div style={{ flex: 1 }}>
                      <Typography.Text strong style={{ fontSize: 16, display: "block", marginBottom: 6 }}>
                        {ex.title.replace(/ \((CSV|JSONL)\)$/, "")}
                      </Typography.Text>
                      <Typography.Text type="secondary">{ex.desc}</Typography.Text>
                    </div>
                    <div style={{ display: "flex", justifyContent: "flex-end" }}>
                      {ex.filters ? (
                        <Dropdown
                          trigger={["click"]}
                          menu={{
                            items: ex.filters.map((f) => ({ key: f.key, label: f.label })),
                            onClick: ({ key }) => download(ex.name, key),
                          }}
                        >
                          <Button type="primary" shape="round" icon={<DownloadOutlined />}>
                            <DownOutlined />
                          </Button>
                        </Dropdown>
                      ) : (
                        <Tooltip title={`Download ${ex.name}`}>
                          <Button
                            type="primary"
                            shape="circle"
                            size="large"
                            icon={<DownloadOutlined />}
                            aria-label={`Download ${ex.title}`}
                            onClick={() => download(ex.name)}
                          />
                        </Tooltip>
                      )}
                    </div>
                  </Card>
                </Col>
              );
            })}
          </Row>
            ),
          },
          {
            key: "retrain",
            label: "Retrain",
            children: (
              <ReadOnly allowed={canTrain}>
              <Row gutter={[20, 20]}>
                <Col xs={24} xl={14}>
                  <Card
                    styles={{ body: { padding: 24 } }}
                    title={
                      <Space>
                        <ExperimentOutlined /> AI retraining (spark dual-head)
                      </Space>
                    }
                  >
                    <Typography.Paragraph type="secondary" style={{ marginBottom: 20 }}>
                      Verified labels and incorrect-detection flags feed a training manifest. A run trains a{" "}
                      <strong>candidate</strong> weight file; production weights are never swapped
                      automatically.
                    </Typography.Paragraph>

                    {retrain && (
                      <div style={{ marginBottom: 24 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 12 }}>
                          <Space>
                            <Typography.Text strong>Readiness</Typography.Text>
                            {retrain.readiness.labelled_total >= retrain.readiness.target_min_labels ? (
                              <Tag color="green" style={{ margin: 0 }}>Ready to retrain</Tag>
                            ) : (
                              <Tag color="gold" style={{ margin: 0 }}>
                                {retrain.readiness.target_min_labels - retrain.readiness.labelled_total} more
                                labels recommended
                              </Tag>
                            )}
                          </Space>
                          {retrain.queued_incorrect_count > 0 && (
                            <Tag color="red" style={{ margin: 0 }}>
                              {retrain.queued_incorrect_count} incorrect flags queued
                            </Tag>
                          )}
                        </div>
                        {[
                          {
                            label: "Verified labels",
                            have: retrain.readiness.labelled_total,
                            need: retrain.readiness.target_min_labels,
                            pct: retrain.readiness.progress_labels,
                          },
                          {
                            label: "Arc positives",
                            have: retrain.readiness.positives_total,
                            need: retrain.readiness.target_min_positives,
                            pct: retrain.readiness.progress_positives,
                          },
                        ].map((r) => (
                          <div key={r.label} style={{ marginBottom: 12 }}>
                            <div style={{ display: "flex", justifyContent: "space-between" }}>
                              <Typography.Text type="secondary">{r.label}</Typography.Text>
                              <Typography.Text>
                                {r.have} / {r.need}
                              </Typography.Text>
                            </div>
                            <Progress percent={Math.round(r.pct * 100)} />
                          </div>
                        ))}
                      </div>
                    )}

                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <Typography.Text strong>Classes to retrain on</Typography.Text>
                      {retrain && (retrain.classes?.length ?? 0) > 0 && (
                        <Space size={0}>
                          <Button
                            type="link"
                            size="small"
                            onClick={() => setPickedClasses((retrain.classes ?? []).map((c) => c.name))}
                          >
                            Select all
                          </Button>
                          <Button type="link" size="small" onClick={() => setPickedClasses([])}>
                            Clear
                          </Button>
                        </Space>
                      )}
                    </div>
                    <div style={{ display: "flex", flexDirection: "column", gap: 10, margin: "12px 0 8px" }}>
                      {retrain && (retrain.classes?.length ?? 0) > 0 ? (
                        (retrain.classes ?? []).map((c) => {
                          const on = selectedClasses.includes(c.name);
                          return (
                            <div
                              key={c.name}
                              onClick={() =>
                                setPickedClasses(
                                  on ? selectedClasses.filter((n) => n !== c.name) : [...selectedClasses, c.name],
                                )
                              }
                              style={{
                                display: "flex",
                                alignItems: "center",
                                gap: 12,
                                padding: "12px 16px",
                                border: `1px solid ${on ? "#1677ff" : "#e5e7eb"}`,
                                background: on ? "#f0f7ff" : "#fff",
                                borderRadius: 10,
                                cursor: "pointer",
                              }}
                            >
                              <Checkbox checked={on} />
                              <Typography.Text strong style={{ flex: 1 }}>
                                {c.name}
                              </Typography.Text>
                              {c.well_covered && <Tag color="green" style={{ margin: 0 }}>well covered</Tag>}
                              <Typography.Text type="secondary">{c.count} verified</Typography.Text>
                            </div>
                          );
                        })
                      ) : (
                        <Typography.Text type="secondary">No verified labels yet — all data is used.</Typography.Text>
                      )}
                    </div>
                    <Typography.Text type="secondary" style={{ fontSize: 12, display: "block", marginBottom: 24 }}>
                      Classes with {retrain?.well_covered_min ?? 200}+ verified samples start unticked so the run
                      focuses on under-represented ones.
                    </Typography.Text>

                    <div
                      style={{
                        display: "flex",
                        flexWrap: "wrap",
                        gap: 24,
                        padding: "14px 18px",
                        borderRadius: 10,
                        background: "#f5f9ff",
                        border: "1px solid #d6e8ff",
                        marginBottom: 16,
                      }}
                    >
                      {[
                        { v: selectedClasses.length, l: "classes selected" },
                        {
                          v: (retrain?.classes ?? [])
                            .filter((c) => selectedClasses.includes(c.name))
                            .reduce((n, c) => n + c.count, 0),
                          l: "verified labels",
                        },
                        { v: retrain?.queued_incorrect_count ?? 0, l: "flagged incorrect" },
                      ].map((x) => (
                        <div key={x.l}>
                          <div style={{ fontSize: 22, fontWeight: 700, lineHeight: 1.1 }}>{x.v}</div>
                          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                            {x.l}
                          </Typography.Text>
                        </div>
                      ))}
                      <Typography.Text type="secondary" style={{ fontSize: 12, alignSelf: "center", flex: 1, minWidth: 140 }}>
                        This run will train on the selection above.
                      </Typography.Text>
                    </div>

                    <Space size={12} wrap>
                      <Popconfirm
                        title="Start retraining?"
                        description={`Trains a candidate model on ${selectedClasses.length} class(es). Production weights are not changed.`}
                        okText="Start retrain"
                        disabled={retrain?.job.running}
                        onConfirm={() => void kickRetrain(false)}
                      >
                        <Button
                          type="primary"
                          size="large"
                          icon={<ExperimentOutlined />}
                          loading={retrainBusy || retrain?.job.running}
                          disabled={retrain?.job.running}
                        >
                          Retrain AI now
                        </Button>
                      </Popconfirm>
                      <Tooltip title="Short dry-run for demo status panel">
                        <Button
                          size="large"
                          loading={retrainBusy || retrain?.job.running}
                          disabled={retrain?.job.running}
                          onClick={() => void kickRetrain(true)}
                        >
                          Smoke retrain (quick)
                        </Button>
                      </Tooltip>
                    </Space>

                    {retrain?.job && (
                      <div
                        style={{
                          marginTop: 24,
                          padding: 16,
                          borderRadius: 10,
                          background: "#fafafa",
                          border: "1px solid #f0f0f0",
                        }}
                      >
                        <Space direction="vertical" size={6} style={{ width: "100%" }}>
                          <Space>
                            <Typography.Text strong>Last job</Typography.Text>
                            <Tag color={retrain.job.running ? "processing" : "default"} style={{ margin: 0 }}>
                              {retrain.job.running ? "running" : "idle"}
                            </Tag>
                            {retrain.job.triggered_by && (
                              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                                via {retrain.job.triggered_by}
                                {retrain.job.smoke ? " · smoke" : ""}
                              </Typography.Text>
                            )}
                          </Space>
                          {retrain.job.finished_at && (
                            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                              Finished {new Date(retrain.job.finished_at).toLocaleString()}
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
                      </div>
                    )}
                  </Card>
                </Col>

                <Col xs={24} xl={10}>
                  <Space direction="vertical" size={20} style={{ width: "100%" }}>
                    {scheduleDraft && (
                      <Card styles={{ body: { padding: 24 } }} title="Retrain schedule">
                        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                            <Typography.Text>Scheduled retraining</Typography.Text>
                            <Switch
                              checked={scheduleDraft.enabled}
                              onChange={(enabled) => setScheduleDraft((s) => (s ? { ...s, enabled } : s))}
                            />
                          </div>
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                            <Typography.Text>Run every</Typography.Text>
                            <Space>
                              <InputNumber
                                min={1}
                                max={365}
                                value={scheduleDraft.interval_days}
                                onChange={(v) =>
                                  setScheduleDraft((s) =>
                                    s && typeof v === "number" ? { ...s, interval_days: v } : s,
                                  )
                                }
                              />
                              <Typography.Text type="secondary">days</Typography.Text>
                            </Space>
                          </div>
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                            <Typography.Text>Minimum verified labels</Typography.Text>
                            <InputNumber
                              min={1}
                              max={10000}
                              value={scheduleDraft.min_verified_labels}
                              onChange={(v) =>
                                setScheduleDraft((s) =>
                                  s && typeof v === "number" ? { ...s, min_verified_labels: v } : s,
                                )
                              }
                            />
                          </div>
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                            <Typography.Text>Also run when readiness is met</Typography.Text>
                            <Switch
                              checked={scheduleDraft.run_when_ready}
                              onChange={(run_when_ready) =>
                                setScheduleDraft((s) => (s ? { ...s, run_when_ready } : s))
                              }
                            />
                          </div>
                          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                            {retrain?.schedule.enabled && retrain.schedule.next_run_at
                              ? `Next run ${new Date(retrain.schedule.next_run_at).toLocaleString()}`
                              : "Schedule is off. Retraining only runs when you start it."}
                          </Typography.Text>
                          <Button type="primary" loading={retrainBusy} onClick={() => void saveRetrainSchedule()}>
                            Save schedule
                          </Button>
                        </div>
                      </Card>
                    )}

                    <Card
                      styles={{ body: { padding: 24 } }}
                      title={
                        <Space>
                          <ExperimentOutlined /> Atypical holding area
                          {holding && <Tag style={{ margin: 0 }}>{holding.total} held</Tag>}
                        </Space>
                      }
                    >
                      <Typography.Paragraph type="secondary" style={{ marginBottom: 20 }}>
                        Low-confidence or unusual detections wait here until enough similar samples
                        accumulate, then the whole group is released into the next retrain batch.
                      </Typography.Paragraph>
                      <div
                        style={{
                          display: "flex",
                          flexWrap: "wrap",
                          alignItems: "center",
                          justifyContent: "space-between",
                          gap: 12,
                          marginBottom: 20,
                        }}
                      >
                        <Space>
                          <Typography.Text>Release at</Typography.Text>
                          <InputNumber
                            min={holding?.min ?? 8}
                            max={holding?.max ?? 10}
                            value={holding?.threshold ?? 8}
                            onChange={(v) =>
                              typeof v === "number" &&
                              void holdingAction(() => setHoldingThreshold(v), () => `Release threshold set to ${v}`)
                            }
                          />
                          <Typography.Text type="secondary">samples</Typography.Text>
                        </Space>
                        <Button
                          type="primary"
                          ghost
                          icon={<ReloadOutlined />}
                          onClick={() =>
                            void holdingAction(scanHolding, (r) => `${r.added} low-confidence clip(s) moved to holding`)
                          }
                        >
                          Scan for atypical
                        </Button>
                      </div>
                      {!holding || holding.groups.length === 0 ? (
                        <Empty
                          image={Empty.PRESENTED_IMAGE_SIMPLE}
                          description="Nothing held yet. Run a scan to collect low-confidence clips."
                        />
                      ) : (
                        <List
                          dataSource={holding.groups}
                          renderItem={(g) => (
                            <List.Item
                              actions={[
                                <Button
                                  key="release"
                                  type="primary"
                                  disabled={!g.ready}
                                  onClick={() =>
                                    void holdingAction(
                                      () => releaseHoldingGroup(g.group),
                                      (r) => `${r.released} sample(s) released to the next retrain batch`,
                                    )
                                  }
                                >
                                  Release batch
                                </Button>,
                              ]}
                            >
                              <Space direction="vertical" size={6} style={{ width: "100%" }}>
                                <Space>
                                  <Tag color={sparkTierColor(g.group)} style={{ margin: 0 }}>{g.group}</Tag>
                                  <Typography.Text strong>
                                    {g.count} / {holding.threshold}
                                  </Typography.Text>
                                  {g.ready ? <Tag color="green">Ready for batch release</Tag> : <Tag>Collecting</Tag>}
                                </Space>
                                <Progress
                                  percent={Math.min(100, Math.round((g.count / holding.threshold) * 100))}
                                  showInfo={false}
                                />
                                <Space size={4} wrap>
                                  {g.items.map((it) => (
                                    <Tag
                                      key={it.event_id}
                                      closable={canTrain}
                                      onClose={(e) => {
                                        e.preventDefault();
                                        void holdingAction(() => discardHoldingItem(it.event_id), () => "Removed from holding");
                                      }}
                                    >
                                      {it.event_id}
                                    </Tag>
                                  ))}
                                </Space>
                              </Space>
                            </List.Item>
                          )}
                        />
                      )}
                    </Card>
                  </Space>
                </Col>
              </Row>
              </ReadOnly>
            ),
          },
          {
            key: "activity",
            label: "Activity log",
            children: (
          <Card
            styles={{ body: { padding: 24 } }}
          >
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 12,
                marginBottom: 20,
              }}
            >
              <Space size={10}>
                <Typography.Text strong style={{ fontSize: 16 }}>
                  Activity log
                </Typography.Text>
                <Tag>{filteredActivity.length}</Tag>
              </Space>
              <Space size={12} wrap>
                <Select
                  mode="multiple"
                  maxTagCount={0}
                  maxTagPlaceholder={(omitted) => `${omitted.length} selected`}
                  style={{ width: 220 }}
                  placeholder="Category"
                  value={actionFilter}
                  onChange={(v) => {
                    setActionFilter(v);
                    setActivityPage(1);
                  }}
                  options={[...new Set(activity.map((a) => a.action))]
                    .sort()
                    .map((a) => ({ value: a, label: a }))}
                />
                <DatePicker.RangePicker
                  value={dateRange as [Dayjs, Dayjs] | null}
                  onChange={(v) => {
                    setDateRange(v);
                    setActivityPage(1);
                  }}
                />
                <Button type="primary" icon={<ExportOutlined />} onClick={exportActivityCsv}>
                  Export
                </Button>
              </Space>
            </div>
            {actionFilter.length > 0 && (
              <Space size={[8, 8]} wrap style={{ marginBottom: 16 }}>
                <Typography.Text type="secondary">Filtered by:</Typography.Text>
                {actionFilter.map((a) => (
                  <Tag
                    key={a}
                    closable
                    color={activityColor(a)}
                    style={{ fontSize: 13, padding: "2px 10px" }}
                    onClose={(e) => {
                      e.preventDefault();
                      setActionFilter((f) => f.filter((x) => x !== a));
                      setActivityPage(1);
                    }}
                  >
                    {a}
                  </Tag>
                ))}
                <Button
                  type="link"
                  size="small"
                  onClick={() => {
                    setActionFilter([]);
                    setActivityPage(1);
                  }}
                >
                  Clear all
                </Button>
              </Space>
            )}
            <Table
              rowKey={(a) => `${a.ts}-${a.action}-${a.event_id ?? ""}`}
              dataSource={filteredActivity}
              locale={{ emptyText: "No activity yet." }}
              pagination={{
                current: activityPage,
                pageSize: activityPageSize,
                total: filteredActivity.length,
                showLessItems: true,
                showSizeChanger: true,
                pageSizeOptions: [10, 20, 50],
                showTotal: (total, [from, to]) => `${from}–${to} of ${total}`,
                onChange: (page, size) => {
                  setActivityPage(size !== activityPageSize ? 1 : page);
                  setActivityPageSize(size);
                  document.querySelector("main")?.scrollIntoView({ behavior: "smooth", block: "start" });
                },
              }}
              columns={[
                {
                  title: "Time",
                  dataIndex: "ts",
                  width: 190,
                  sorter: (x, y) => x.ts.localeCompare(y.ts),
                  defaultSortOrder: "descend",
                  render: (ts: string) => (
                    <Typography.Text type="secondary">{new Date(ts).toLocaleString()}</Typography.Text>
                  ),
                },
                {
                  title: "Action",
                  dataIndex: "action",
                  width: 190,
                  render: (v: string) => <Tag color={activityColor(v)}>{v}</Tag>,
                },
                {
                  title: "Event",
                  dataIndex: "event_id",
                  width: 110,
                  render: (id?: string) =>
                    id ? <Typography.Text strong>{id}</Typography.Text> : <Typography.Text type="secondary">—</Typography.Text>,
                },
                { title: "User", dataIndex: "actor", width: 130 },
                {
                  title: "Details",
                  dataIndex: "detail",
                  render: (d?: string) => d || <Typography.Text type="secondary">—</Typography.Text>,
                },
              ]}
            />
          </Card>
            ),
          },
        ].filter((tab) => shownTabs[tab.key])}
      />
    </PageContainer>
  );
}
