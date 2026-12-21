import {
  CommentOutlined,
  ExperimentOutlined,
  ExportOutlined,
  LeftOutlined,
  ReloadOutlined,
  RightOutlined,
  ThunderboltFilled,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import {
  Alert,
  App,
  Badge,
  Button,
  Card,
  Col,
  DatePicker,
  InputNumber,
  Progress,
  Row,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table/interface";
import dayjs, { type Dayjs } from "dayjs";
import { useCallback, useEffect, useMemo, useRef, useState, type Key } from "react";
import { useNavigate } from "react-router-dom";
import {
  ApiError,
  fetchAlarmFilters,
  fetchAlarms,
  fetchEvent,
  fetchVlmStatus,
  runEventSparkDetection,
  runEventVlm,
  type AlarmFilterOptions,
  type AlarmQuery,
  type AlarmSummary,
  type EventView,
  type VlmStatus,
} from "../api";
import { formatQueueAiLabel, sparkDetectionFor, sparkTierColor } from "../constants";
import {
  clampEquipmentConfThreshold,
  getSavedEquipmentConfThreshold,
  saveEquipmentConfThreshold,
} from "../settings";
import { LabelStudioProjectSelect } from "../components/LabelStudioProjectSelect";
import { useLabelStudioProjects } from "../hooks/useLabelStudioProjects";

const { RangePicker } = DatePicker;

const PAGE_SIZES = [10, 20, 50, 100];

/**
 * One row: the alarm from the OACS backend, and the demo server's event for it (its AI and OHL
 * results, notes and review page). The demo event's ID is the alarm's source_alarm_id; null when
 * the demo server has no event for the alarm.
 */
interface QueueRow {
  alarm: AlarmSummary;
  event: EventView | null;
}

/** Backend filters set on the page; `from`/`to` come from the date range, paging from the pager. */
type Filters = Omit<AlarmQuery, "from" | "to" | "limit" | "cursor">;

const STATUS_BADGES: Record<string, { status: "default" | "processing" | "success" | "warning"; text: string }> = {
  unverified: { status: "default", text: "Unverified" },
  in_review: { status: "processing", text: "In review" },
  verified: { status: "success", text: "Verified" },
  follow_up: { status: "warning", text: "Follow-up" },
  closed: { status: "default", text: "Closed" },
};

const statusLabel = (s: string) => STATUS_BADGES[s]?.text ?? s;
const options = (values: string[], label: (v: string) => string = (v) => v) =>
  values.map((v) => ({ value: v, label: label(v) }));
const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err));
const dash = <Typography.Text type="secondary">—</Typography.Text>;

/** The demo event for an alarm, or null when the demo server has none. */
async function eventForAlarm(alarm: AlarmSummary): Promise<EventView | null> {
  try {
    return await fetchEvent(alarm.source_alarm_id);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

interface BulkProgressState {
  kind: "vlm" | "equipment" | "spark";
  total: number;
  processed: number;
  ok: number;
  failed: number;
  currentId: string | null;
}

export function AlarmQueue() {
  const navigate = useNavigate();
  const { message } = App.useApp();
  const labelStudio = useLabelStudioProjects();

  const [filterOptions, setFilterOptions] = useState<AlarmFilterOptions | null>(null);
  const [filters, setFilters] = useState<Filters>({});
  const [range, setRange] = useState<[Dayjs | null, Dayjs | null] | null>(null);

  const [rows, setRows] = useState<QueueRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pageSize, setPageSize] = useState(20);
  // The backend pages by cursor: cursors[i] opens page i + 1 (undefined for the first page).
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]);
  const [pageIndex, setPageIndex] = useState(0);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  // Ignores answers to a request that a newer one has replaced.
  const requestSeq = useRef(0);

  const [vlm, setVlm] = useState<VlmStatus | null>(null);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);
  const [bulkRunning, setBulkRunning] = useState<"vlm" | "equipment" | "spark" | null>(null);
  const [bulkProgress, setBulkProgress] = useState<BulkProgressState | null>(null);
  const [equipmentConfThreshold, setEquipmentConfThreshold] = useState(
    getSavedEquipmentConfThreshold,
  );
  const [savedEquipmentConfThreshold, setSavedEquipmentConfThreshold] = useState(
    getSavedEquipmentConfThreshold,
  );
  const pollRef = useRef<number | null>(null);

  const query = useMemo<AlarmQuery>(
    () => ({
      ...filters,
      from: range?.[0]?.format("YYYY-MM-DD"),
      to: range?.[1]?.format("YYYY-MM-DD"),
      limit: pageSize,
    }),
    [filters, range, pageSize],
  );

  const load = useCallback(async () => {
    const seq = ++requestSeq.current;
    setLoading(true);
    setError(null);
    try {
      const page = await fetchAlarms({ ...query, cursor: cursors[pageIndex] });
      const events = await Promise.all(page.items.map(eventForAlarm));
      if (seq !== requestSeq.current) return;
      setRows(page.items.map((alarm, i) => ({ alarm, event: events[i] })));
      setNextCursor(page.next_cursor);
    } catch (err) {
      if (seq === requestSeq.current) setError(errorText(err));
    } finally {
      if (seq === requestSeq.current) setLoading(false);
    }
  }, [query, cursors, pageIndex]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    fetchAlarmFilters().then(setFilterOptions, (err) => setError(errorText(err)));
  }, []);

  /** Any change of filter or page size starts again from the first page. */
  const restart = () => {
    setCursors([undefined]);
    setPageIndex(0);
  };
  const setFilter = <K extends keyof Filters>(key: K, value: Filters[K]) => {
    restart();
    setFilters((f) => ({ ...f, [key]: value }));
  };
  const goNext = () => {
    if (!nextCursor) return;
    setCursors((c) => [...c.slice(0, pageIndex + 1), nextCursor]);
    setPageIndex((i) => i + 1);
  };
  const goPrevious = () => setPageIndex((i) => Math.max(0, i - 1));

  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const pollVlm = useCallback(() => {
    stopPolling();
    pollRef.current = window.setInterval(async () => {
      try {
        const status = await fetchVlmStatus();
        setVlm(status);
        if (!status.running) {
          stopPolling();
          void load();
          if (status.error) message.error(`AI Validation (VLM) failed: ${status.error}`);
          else message.success(`AI Validation (VLM) complete (${status.processed} events)`);
        }
      } catch {
        /* keep polling */
      }
    }, 1500);
  }, [load, message, stopPolling]);

  // Resume polling if an analysis is already running (e.g. after a refresh).
  useEffect(() => {
    fetchVlmStatus()
      .then((status) => {
        setVlm(status);
        if (status.running) pollVlm();
      })
      .catch(() => {});
    return stopPolling;
  }, [pollVlm, stopPolling]);

  const vlmRunning = vlm?.running ?? false;
  // The AI runs on demo events, so only selected alarms that have one can be sent.
  const selectedEventIds = rows
    .filter((r) => r.event && selectedRowKeys.includes(r.alarm.id))
    .map((r) => r.event!.event_id);
  const bulkProgressPercent = bulkProgress?.total
    ? Math.round((bulkProgress.processed / bulkProgress.total) * 100)
    : 0;
  const equipmentConfDirty =
    Math.round(equipmentConfThreshold * 100) !== Math.round(savedEquipmentConfThreshold * 100);

  const replaceEvent = (updated: EventView) => {
    setRows((current) =>
      current.map((row) => (row.event?.event_id === updated.event_id ? { ...row, event: updated } : row)),
    );
  };

  /** Run one AI step on each selected alarm's event, showing progress. */
  const runOnSelected = async (
    kind: BulkProgressState["kind"],
    run: (id: string) => Promise<EventView>,
    done: (ok: number, failed: number) => void,
  ) => {
    const ids = selectedEventIds;
    if (!ids.length) return;
    setBulkRunning(kind);
    setBulkProgress({ kind, total: ids.length, processed: 0, ok: 0, failed: 0, currentId: null });
    let ok = 0;
    let failed = 0;
    try {
      for (const id of ids) {
        setBulkProgress((prev) => (prev ? { ...prev, currentId: id } : prev));
        try {
          replaceEvent(await run(id));
          ok += 1;
        } catch {
          failed += 1;
        }
        setBulkProgress((prev) =>
          prev
            ? {
                ...prev,
                processed: ok + failed,
                ok,
                failed,
                currentId: ok + failed >= ids.length ? null : prev.currentId,
              }
            : prev,
        );
      }
      done(ok, failed);
      setSelectedRowKeys([]);
    } finally {
      setBulkRunning(null);
      setBulkProgress(null);
    }
  };

  const runSelectedSparkDetection = () =>
    runOnSelected("spark", runEventSparkDetection, (ok, failed) =>
      failed
        ? message.warning(`AI detection finished: ${ok} updated, ${failed} failed`)
        : message.success(`AI detection finished for ${ok} selected alarm(s)`),
    );

  const runSelectedVlm = () =>
    runOnSelected("vlm", runEventVlm, (ok, failed) =>
      failed
        ? message.warning(`AI Validation (VLM) finished: ${ok} updated, ${failed} failed`)
        : message.success(`AI Validation (VLM) finished for ${ok} selected alarm(s)`),
    );

  const saveEquipmentConfidence = () => {
    const saved = saveEquipmentConfThreshold(equipmentConfThreshold);
    setEquipmentConfThreshold(saved);
    setSavedEquipmentConfThreshold(saved);
    message.success(`Saved OHL confidence at ${Math.round(saved * 100)}%`);
  };

  const renderOhlStatus = (event: EventView) => {
    const detection = event.equipment_detection;
    if (detection.status === "not_analyzed") {
      return <Tag>Not run</Tag>;
    }

    if (detection.status === "error") {
      return (
        <Tooltip title={detection.error ?? "OHL detection failed"}>
          <Tag color="error">Error</Tag>
        </Tooltip>
      );
    }

    const maxConfidence =
      Math.max(
        detection.summary.max_confidence,
        detection.summary.max_neutral_confidence ?? 0,
      ) * 100;
    const threshold =
      detection.confidence_threshold == null
        ? null
        : Math.round(detection.confidence_threshold * 100);
    const tooltip = [
      `${detection.summary.segment_count} segment(s)`,
      `${detection.summary.box_count + (detection.summary.neutral_box_count ?? 0)} box(es)`,
      `max ${maxConfidence.toFixed(0)}%`,
      threshold == null ? null : `threshold ${threshold}%`,
    ]
      .filter(Boolean)
      .join(" · ");

    const classNames = [
      ...new Set(
        [detection.sides.left, detection.sides.right].flatMap((side) =>
          (side?.segments ?? []).map((seg) => seg.class_name).filter(Boolean),
        ),
      ),
    ];
    const label = classNames.length
      ? classNames.join(" · ")
      : detection.summary.detected
        ? "Detected"
        : "No OHL";

    return (
      <Tooltip title={tooltip}>
        <Space size={4}>
          <Tag color={detection.summary.detected ? "green" : "default"}>{label}</Tag>
          {detection.summary.segment_count > 0 && (
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {detection.summary.segment_count}
            </Typography.Text>
          )}
        </Space>
      </Tooltip>
    );
  };

  const lineName = useCallback(
    (code: string) => filterOptions?.lines.find((l) => l.code === code)?.name ?? code,
    [filterOptions],
  );

  // Trains offered are those of the chosen lines, or of every line.
  const trainOptions = useMemo(() => {
    const lines = filterOptions?.lines ?? [];
    const chosen = filters.line?.length ? lines.filter((l) => filters.line!.includes(l.code)) : lines;
    return options([...new Set(chosen.flatMap((l) => l.trains))].sort());
  }, [filterOptions, filters.line]);

  const columns: ColumnsType<QueueRow> = [
    {
      title: "Alarm ID",
      key: "alarm_id",
      width: 100,
      render: (_, r) => <Typography.Text strong>{r.alarm.source_alarm_id}</Typography.Text>,
    },
    {
      title: "Time",
      key: "time",
      width: 150,
      render: (_, r) => dayjs(r.alarm.occurred_at).format("YYYY-MM-DD HH:mm"),
    },
    {
      title: "Line / train",
      key: "line",
      width: 150,
      render: (_, r) => (
        <Space direction="vertical" size={0}>
          <Typography.Text>{lineName(r.alarm.line_code)}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {r.alarm.train_no}
            {r.alarm.track ? ` · ${r.alarm.track}` : ""}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: "Section",
      key: "section",
      width: 190,
      render: (_, r) => r.alarm.fault_section ?? dash,
    },
    {
      title: "Fault",
      key: "fault",
      width: 150,
      render: (_, r) =>
        r.alarm.fault_type ? (
          <Space direction="vertical" size={0}>
            <Typography.Text>{r.alarm.fault_type}</Typography.Text>
            {r.alarm.fault_value !== null && (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {r.alarm.fault_value}
                {r.alarm.fault_unit ? ` ${r.alarm.fault_unit}` : ""}
                {r.alarm.grade ? ` · grade ${r.alarm.grade}` : ""}
              </Typography.Text>
            )}
          </Space>
        ) : (
          dash
        ),
    },
    {
      title: "Status",
      key: "status",
      width: 110,
      render: (_, r) => {
        const badge = STATUS_BADGES[r.alarm.verification_status];
        return badge ? <Badge status={badge.status} text={badge.text} /> : r.alarm.verification_status;
      },
    },
    {
      title: "Confidence",
      key: "confidence",
      width: 100,
      render: (_, r) => {
        if (!r.event) return dash;
        const spark = sparkDetectionFor(r.event);
        if (spark.status === "not_analyzed") return dash;
        if (!spark.summary.detected && spark.status === "analyzed") return dash;
        const conf =
          spark.summary.peak_tier_conf != null
            ? spark.summary.peak_tier_conf
            : spark.summary.max_spark_conf;
        return <Typography.Text>{(conf * 100).toFixed(0)}%</Typography.Text>;
      },
    },
    {
      title: "AI label",
      key: "ai_label",
      width: 200,
      render: (_, r) => {
        if (!r.event) return dash;
        const spark = sparkDetectionFor(r.event);
        const label = formatQueueAiLabel(r.event);
        if (spark.status === "error") {
          return (
            <Tooltip title={spark.error ?? "Spark detection failed"}>
              <Tag color="error">{label}</Tag>
            </Tooltip>
          );
        }
        const tierTag = spark.summary.peak_tier ?? label;
        return (
          <Tooltip title={label}>
            <Tag color={sparkTierColor(tierTag)}>{label}</Tag>
          </Tooltip>
        );
      },
    },
    {
      title: "OHL label",
      key: "ohl",
      width: 170,
      render: (_, r) => (r.event ? renderOhlStatus(r.event) : dash),
    },
    {
      title: "Notes",
      key: "comments",
      width: 70,
      align: "center",
      render: (_, r) =>
        r.event && r.event.comments.length > 0 ? (
          <Badge count={r.event.comments.length} size="small">
            <CommentOutlined />
          </Badge>
        ) : (
          dash
        ),
    },
    {
      title: "Actions",
      key: "actions",
      width: 150,
      align: "center",
      fixed: "right",
      render: (_, r) => (
        <Tooltip title={r.event ? null : "No demo event for this alarm, so nothing to review yet"}>
          <Button
            size="small"
            disabled={!r.event}
            onClick={(e) => {
              e.stopPropagation();
              navigate(`/verify/${r.alarm.source_alarm_id}`);
            }}
          >
            Review detection
          </Button>
        </Tooltip>
      ),
    },
  ];

  const selectedWithoutEvent = selectedRowKeys.length - selectedEventIds.length;

  return (
    <PageContainer
      header={{
        title: "Alarm Queue",
        breadcrumb: { items: [{ title: "OACS" }, { title: "Alarm Queue" }] },
      }}
      content="A flash away from the pantograph–contact-wire contact point is a false alarm. Use Review detection to open an alarm."
      extra={[
        <Space key="queue-actions" direction="vertical" align="end" size={6}>
          <div style={{ width: 280 }}>
            <LabelStudioProjectSelect
              size="small"
              showOpenLink={false}
              value={labelStudio.projectId}
              onChange={labelStudio.setProjectId}
            />
          </div>
          <Space wrap>
            <Tooltip title="Run spark dual-head detection (primary alarm AI)">
              <Button
                icon={<ThunderboltFilled />}
                disabled={!selectedEventIds.length || !!bulkRunning}
                loading={bulkRunning === "spark"}
                onClick={runSelectedSparkDetection}
              >
                Run AI detection
              </Button>
            </Tooltip>
            <Tooltip title="Optional MiniCPM validator — does not set queue tier">
              <Button
                icon={<ExperimentOutlined />}
                disabled={!selectedEventIds.length || !!bulkRunning || vlmRunning}
                loading={bulkRunning === "vlm"}
                onClick={runSelectedVlm}
              >
                AI Validation (VLM)
              </Button>
            </Tooltip>
          </Space>
          <Space size={8}>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              OHL confidence
            </Typography.Text>
            <InputNumber
              min={1}
              max={99}
              step={5}
              value={Math.round(equipmentConfThreshold * 100)}
              formatter={(value) => `${value}%`}
              parser={(value) => Number(value?.replace("%", "") ?? 35)}
              disabled={!!bulkRunning}
              onChange={(value) => {
                if (typeof value === "number" && Number.isFinite(value)) {
                  setEquipmentConfThreshold(clampEquipmentConfThreshold(value / 100));
                }
              }}
              style={{ width: 86 }}
            />
            <Button
              disabled={!equipmentConfDirty || !!bulkRunning}
              onClick={saveEquipmentConfidence}
            >
              Save
            </Button>
          </Space>
          <Button
            icon={<ExportOutlined />}
            href="http://192.168.50.214:8081/projects/4/data"
            target="_blank"
            rel="noreferrer"
          >
            Label Studio
          </Button>
        </Space>,
      ]}
    >
      {bulkProgress && (
        <Card size="small" style={{ marginBottom: 16 }}>
          <Space direction="vertical" style={{ width: "100%" }} size={4}>
            <Space wrap>
              {bulkProgress.kind === "vlm" ? (
                <ExperimentOutlined style={{ color: "#1677ff" }} />
              ) : bulkProgress.kind === "spark" ? (
                <ThunderboltFilled style={{ color: "#fa541c" }} />
              ) : (
                <ThunderboltFilled style={{ color: "#fa8c16" }} />
              )}
              <Typography.Text strong>
                {bulkProgress.kind === "vlm"
                  ? "AI Validation (VLM)"
                  : bulkProgress.kind === "spark"
                    ? "AI detection (spark dual-head)"
                    : "OHL equipment detection"}
                {bulkRunning === bulkProgress.kind ? " running" : " complete"}
              </Typography.Text>
              <Typography.Text type="secondary">
                {bulkProgress.processed}/{bulkProgress.total} alarms
                {bulkProgress.currentId ? ` · current ${bulkProgress.currentId}` : ""}
              </Typography.Text>
              <Tag color="success">{bulkProgress.ok} updated</Tag>
              {bulkProgress.failed > 0 && <Tag color="error">{bulkProgress.failed} failed</Tag>}
            </Space>
            <Progress
              percent={bulkProgressPercent}
              status={
                bulkProgress.failed > 0
                  ? "exception"
                  : bulkRunning === bulkProgress.kind
                    ? "active"
                    : "success"
              }
              size="small"
            />
          </Space>
        </Card>
      )}

      {vlm && (vlmRunning || vlm.finishedAt) && (
        <Card size="small" style={{ marginBottom: 16 }}>
          <Space direction="vertical" style={{ width: "100%" }} size={4}>
            <Space>
              <ExperimentOutlined style={{ color: "#1677ff" }} />
              <Typography.Text strong>
                {vlmRunning ? "AI Validation (VLM) running" : "Last AI Validation (VLM)"}
              </Typography.Text>
              <Typography.Text type="secondary">
                {vlm.processed}/{vlm.total} events
                {vlm.lastEvent ? ` · latest ${vlm.lastEvent}` : ""}
              </Typography.Text>
              {vlmRunning && vlm.modelState === "loading" && (
                <Tag color="processing">loading model…</Tag>
              )}
              {vlm.modelState === "ready" && <Tag color="success">AI engine ready</Tag>}
            </Space>
            <Progress
              percent={vlm.total ? Math.round((vlm.processed / vlm.total) * 100) : 0}
              status={vlm.error ? "exception" : vlmRunning ? "active" : "success"}
              size="small"
            />
            {vlm.error && (
              <Typography.Text type="danger" style={{ fontSize: 12 }}>
                {vlm.error}
              </Typography.Text>
            )}
          </Space>
        </Card>
      )}

      <Card size="small" style={{ marginBottom: 16 }}>
        <Row gutter={[12, 12]}>
          <Col xs={12} md={8} lg={4}>
            <Select
              mode="multiple"
              allowClear
              style={{ width: "100%" }}
              placeholder="Line"
              options={(filterOptions?.lines ?? []).map((l) => ({ value: l.code, label: l.name }))}
              value={filters.line}
              onChange={(v) => setFilter("line", v)}
              maxTagCount="responsive"
            />
          </Col>
          <Col xs={12} md={8} lg={4}>
            <Select
              mode="multiple"
              allowClear
              style={{ width: "100%" }}
              placeholder="Train"
              options={trainOptions}
              value={filters.train}
              onChange={(v) => setFilter("train", v)}
              maxTagCount="responsive"
            />
          </Col>
          <Col xs={24} md={8} lg={6}>
            <RangePicker
              style={{ width: "100%" }}
              value={range}
              minDate={filterOptions?.earliest ? dayjs(filterOptions.earliest) : undefined}
              maxDate={filterOptions?.latest ? dayjs(filterOptions.latest) : undefined}
              onChange={(v) => {
                restart();
                setRange(v);
              }}
            />
          </Col>
          <Col xs={12} md={8} lg={5}>
            <Select
              mode="multiple"
              allowClear
              style={{ width: "100%" }}
              placeholder="Status"
              options={options(filterOptions?.verification_statuses ?? [], statusLabel)}
              value={filters.status}
              onChange={(v) => setFilter("status", v)}
              maxTagCount="responsive"
            />
          </Col>
          <Col xs={12} md={8} lg={5}>
            <Select
              allowClear
              style={{ width: "100%" }}
              placeholder="Media completeness"
              options={[
                { label: "Complete", value: "true" },
                { label: "Incomplete", value: "false" },
              ]}
              value={filters.media_complete === undefined ? undefined : String(filters.media_complete)}
              onChange={(v?: string) =>
                setFilter("media_complete", v === undefined ? undefined : v === "true")
              }
            />
          </Col>
          <Col xs={12} md={8} lg={4}>
            <Select
              mode="multiple"
              allowClear
              style={{ width: "100%" }}
              placeholder="Fault type"
              options={options(filterOptions?.fault_types ?? [])}
              value={filters.fault_type}
              onChange={(v) => setFilter("fault_type", v)}
              maxTagCount="responsive"
            />
          </Col>
          <Col xs={12} md={8} lg={5}>
            <Select
              mode="multiple"
              allowClear
              style={{ width: "100%" }}
              placeholder="Section"
              options={options(filterOptions?.fault_sections ?? [])}
              value={filters.fault_section}
              onChange={(v) => setFilter("fault_section", v)}
              maxTagCount="responsive"
            />
          </Col>
          <Col xs={12} md={8} lg={3}>
            <Select
              mode="multiple"
              allowClear
              style={{ width: "100%" }}
              placeholder="Track"
              options={options(filterOptions?.tracks ?? [])}
              value={filters.track}
              onChange={(v) => setFilter("track", v)}
            />
          </Col>
          <Col xs={12} md={8} lg={3}>
            <Select
              mode="multiple"
              allowClear
              style={{ width: "100%" }}
              placeholder="Grade"
              options={options(filterOptions?.grades ?? [])}
              value={filters.grade}
              onChange={(v) => setFilter("grade", v)}
            />
          </Col>
          <Col xs={12} md={8} lg={5}>
            <Select
              mode="multiple"
              allowClear
              style={{ width: "100%" }}
              placeholder="Context"
              options={options(filterOptions?.context_labels ?? [])}
              value={filters.context_label}
              onChange={(v) => setFilter("context_label", v)}
              maxTagCount="responsive"
            />
          </Col>
          <Col xs={24} md={8} lg={4}>
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>
              Refresh
            </Button>
          </Col>
        </Row>
      </Card>

      {error && (
        <Alert type="error" showIcon message="Could not load alarms" description={error} style={{ marginBottom: 16 }} />
      )}
      {selectedWithoutEvent > 0 && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message={`${selectedWithoutEvent} selected alarm(s) have no demo event, so the AI actions skip them.`}
        />
      )}

      <Card size="small" styles={{ body: { padding: 0 } }}>
        <Table<QueueRow>
          rowKey={(r) => r.alarm.id}
          rowSelection={{
            selectedRowKeys,
            preserveSelectedRowKeys: true,
            onChange: setSelectedRowKeys,
          }}
          columns={columns}
          dataSource={rows}
          loading={loading}
          size="middle"
          scroll={{ x: 1500 }}
          pagination={false}
          footer={() => (
            <Space style={{ width: "100%", justifyContent: "space-between" }}>
              <Typography.Text type="secondary">
                Page {pageIndex + 1} · {rows.length} alarm{rows.length === 1 ? "" : "s"}
              </Typography.Text>
              <Space>
                <Select
                  size="small"
                  value={pageSize}
                  options={PAGE_SIZES.map((n) => ({ value: n, label: `${n} / page` }))}
                  onChange={(n: number) => {
                    restart();
                    setPageSize(n);
                  }}
                />
                <Button size="small" icon={<LeftOutlined />} disabled={pageIndex === 0 || loading} onClick={goPrevious}>
                  Previous
                </Button>
                <Button size="small" disabled={!nextCursor || loading} onClick={goNext}>
                  Next <RightOutlined />
                </Button>
              </Space>
            </Space>
          )}
        />
      </Card>
    </PageContainer>
  );
}
