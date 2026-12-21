import {
  CommentOutlined,
  ExperimentOutlined,
  ExportOutlined,
  FilterOutlined,
  LeftOutlined,
  RightOutlined,
  SettingOutlined,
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
  Empty,
  InputNumber,
  Popover,
  Progress,
  Row,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Typography,
  theme,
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
  const { token } = theme.useToken();
  const [showMoreFilters, setShowMoreFilters] = useState(false);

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
      render: (_, r) => (
        <Typography.Text strong style={{ fontFamily: token.fontFamilyCode }}>
          {r.alarm.source_alarm_id}
        </Typography.Text>
      ),
    },
    {
      title: "Time",
      key: "time",
      width: 130,
      render: (_, r) => (
        <Space direction="vertical" size={0}>
          <Typography.Text>{dayjs(r.alarm.occurred_at).format("DD MMM YYYY")}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {dayjs(r.alarm.occurred_at).format("HH:mm")}
          </Typography.Text>
        </Space>
      ),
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
      title: "AI label",
      key: "ai_label",
      width: 230,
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
        const showConf = spark.status === "analyzed" && spark.summary.detected;
        const conf = spark.summary.peak_tier_conf ?? spark.summary.max_spark_conf;
        return (
          <Tooltip title={showConf ? `${label} · ${(conf * 100).toFixed(0)}% confidence` : label}>
            <Space size={4}>
              <Tag color={sparkTierColor(tierTag)} style={{ marginInlineEnd: 0 }}>{label}</Tag>
              {showConf && (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  {(conf * 100).toFixed(0)}%
                </Typography.Text>
              )}
            </Space>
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
  ];

  const selectedWithoutEvent = selectedRowKeys.length - selectedEventIds.length;

  // The filters most people use stay in view; the rest sit behind "More filters".
  const moreFilterKeys: (keyof Filters)[] = ["fault_section", "track", "grade", "context_label", "media_complete"];
  const isSet = (v: unknown) => (Array.isArray(v) ? v.length > 0 : v !== undefined && v !== null);
  const moreFiltersActive = moreFilterKeys.filter((k) => isSet(filters[k])).length;
  const anyFilterActive =
    Object.values(filters).some(isSet) || Boolean(range?.[0] || range?.[1]);
  const clearFilters = () => {
    restart();
    setFilters({});
    setRange(null);
  };

  const settingsPanel = (
    <Space direction="vertical" size={16} style={{ width: 300 }}>
      <div>
        <Typography.Text strong>Label Studio project</Typography.Text>
        <div style={{ marginTop: 6 }}>
          <LabelStudioProjectSelect
            size="small"
            showOpenLink={false}
            value={labelStudio.projectId}
            onChange={labelStudio.setProjectId}
          />
        </div>
      </div>
      <div>
        <Typography.Text strong>OHL confidence threshold</Typography.Text>
        <div>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            OHL equipment found below this confidence is ignored.
          </Typography.Text>
        </div>
        <Space size={8} style={{ marginTop: 6 }}>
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
            style={{ width: 90 }}
          />
          <Button
            type="primary"
            disabled={!equipmentConfDirty || !!bulkRunning}
            onClick={saveEquipmentConfidence}
          >
            Save
          </Button>
        </Space>
      </div>
    </Space>
  );

  const multiSelect = (
    key: "line" | "train" | "status" | "fault_type" | "fault_section" | "track" | "grade" | "context_label",
    placeholder: string,
    opts: { value: string; label: string }[],
  ) => (
    <Select
      mode="multiple"
      allowClear
      style={{ width: "100%" }}
      placeholder={placeholder}
      options={opts}
      value={filters[key] as string[] | undefined}
      onChange={(v: string[]) => setFilter(key, v)}
      maxTagCount="responsive"
    />
  );

  const bulkLabel =
    bulkProgress?.kind === "vlm"
      ? "AI Validation (VLM)"
      : bulkProgress?.kind === "spark"
        ? "AI detection"
        : "OHL equipment detection";

  return (
    <PageContainer
      header={{ title: "Alarm Queue" }}
      breadcrumbRender={false}
      extra={[
        <Button
          key="label-studio"
          type="text"
          icon={<ExportOutlined />}
          href="http://192.168.50.214:8081/projects/4/data"
          target="_blank"
          rel="noreferrer"
        >
          Label Studio
        </Button>,
        <Popover key="settings" trigger="click" placement="bottomRight" title="Queue settings" content={settingsPanel}>
          <Tooltip title="Queue settings">
            <Button icon={<SettingOutlined />} />
          </Tooltip>
        </Popover>,
      ]}
    >
      {/* AI Validation (VLM) status is hidden with its button: the VLM is not in the tender scope.
      {vlm && (vlmRunning || vlm.finishedAt) && ( ... )}
      */}

      {error && (
        <Alert type="error" showIcon message="Could not load alarms" description={error} style={{ marginBottom: 16 }} />
      )}

      <Card
        styles={{ body: { padding: 0 } }}
        style={{ borderRadius: 12, overflow: "hidden", boxShadow: token.boxShadowTertiary }}
      >
        {/* Filters on the left, the AI action on the right. */}
        <div style={{ padding: "16px 16px 12px" }}>
          <Row gutter={[12, 12]} align="middle" wrap>
            <Col flex="auto">
              <Row gutter={[8, 8]}>
                <Col xs={12} md={8} lg={4}>
                  {multiSelect(
                    "line",
                    "Line",
                    (filterOptions?.lines ?? []).map((l) => ({ value: l.code, label: l.name })),
                  )}
                </Col>
                <Col xs={12} md={8} lg={4}>
                  {multiSelect("train", "Train", trainOptions)}
                </Col>
                <Col xs={24} md={8} lg={7}>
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
                <Col xs={12} md={8} lg={4}>
                  {multiSelect("status", "Status", options(filterOptions?.verification_statuses ?? [], statusLabel))}
                </Col>
                <Col xs={12} md={8} lg={5}>
                  {multiSelect("fault_type", "Fault type", options(filterOptions?.fault_types ?? []))}
                </Col>
              </Row>
            </Col>
            <Col flex="none">
              <Space size={8}>
                <Badge count={moreFiltersActive} size="small">
                  <Button
                    type={showMoreFilters ? "primary" : "default"}
                    ghost={showMoreFilters}
                    icon={<FilterOutlined />}
                    onClick={() => setShowMoreFilters((s) => !s)}
                  >
                    More filters
                  </Button>
                </Badge>
                {anyFilterActive && (
                  <Button type="link" onClick={clearFilters} style={{ paddingInline: 4 }}>
                    Clear all
                  </Button>
                )}
              </Space>
            </Col>
          </Row>
          {showMoreFilters && (
            <Row gutter={[8, 8]} style={{ marginTop: 8 }}>
              <Col xs={12} md={8} lg={5}>
                {multiSelect("fault_section", "Section", options(filterOptions?.fault_sections ?? []))}
              </Col>
              <Col xs={12} md={8} lg={4}>
                {multiSelect("track", "Track", options(filterOptions?.tracks ?? []))}
              </Col>
              <Col xs={12} md={8} lg={4}>
                {multiSelect("grade", "Grade", options(filterOptions?.grades ?? []))}
              </Col>
              <Col xs={12} md={8} lg={5}>
                {multiSelect("context_label", "Context", options(filterOptions?.context_labels ?? []))}
              </Col>
              <Col xs={12} md={8} lg={6}>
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
            </Row>
          )}
        </div>

        {/* Selection bar: what is ticked, and the AI action to run on it. */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
            flexWrap: "wrap",
            minHeight: 48,
            padding: "8px 16px",
            background: selectedRowKeys.length ? token.colorPrimaryBg : token.colorFillQuaternary,
            borderTop: `1px solid ${token.colorBorderSecondary}`,
            borderBottom: `1px solid ${token.colorBorderSecondary}`,
            transition: "background 0.2s",
          }}
        >
          {selectedRowKeys.length ? (
            <Space size={8} wrap>
              <Typography.Text strong>
                {selectedRowKeys.length} alarm{selectedRowKeys.length === 1 ? "" : "s"} selected
              </Typography.Text>
              {selectedWithoutEvent > 0 && (
                <Typography.Text type="secondary">
                  ({selectedWithoutEvent} without footage will be skipped)
                </Typography.Text>
              )}
              <Button type="link" size="small" onClick={() => setSelectedRowKeys([])} disabled={!!bulkRunning}>
                Clear selection
              </Button>
            </Space>
          ) : (
            <Typography.Text type="secondary">
              {loading ? "Loading alarms…" : `${rows.length} alarm${rows.length === 1 ? "" : "s"} on this page`}
            </Typography.Text>
          )}
          <Space wrap>
            <Tooltip
              title={
                selectedEventIds.length
                  ? "Find sparks in the footage and set each alarm's AI label"
                  : "Select alarms with the checkboxes first"
              }
            >
              <Button
                type="primary"
                icon={<ThunderboltFilled />}
                disabled={!selectedEventIds.length || !!bulkRunning}
                loading={bulkRunning === "spark"}
                onClick={runSelectedSparkDetection}
              >
                {selectedEventIds.length
                  ? `Run AI detection (${selectedEventIds.length})`
                  : "Run AI detection"}
              </Button>
            </Tooltip>
            {/* AI Validation (VLM) is hidden: it is not in the tender scope.
            <Tooltip title="Optional second opinion from the vision-language model; it does not change the AI label">
              <Button
                icon={<ExperimentOutlined />}
                disabled={!selectedEventIds.length || !!bulkRunning || vlmRunning}
                loading={bulkRunning === "vlm"}
                onClick={runSelectedVlm}
              >
                AI Validation (VLM)
              </Button>
            </Tooltip>
            */}
          </Space>
        </div>

        {/* Progress of an AI run on the selected alarms. */}
        {bulkProgress && (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 12,
              flexWrap: "wrap",
              padding: "8px 16px",
              borderBottom: `1px solid ${token.colorBorderSecondary}`,
            }}
          >
            <ThunderboltFilled style={{ color: token.colorWarning }} />
            <Typography.Text strong>
              {bulkLabel}
              {bulkRunning === bulkProgress.kind ? " running" : " complete"}
            </Typography.Text>
            <Typography.Text type="secondary">
              {bulkProgress.processed}/{bulkProgress.total}
              {bulkProgress.currentId ? ` · now on ${bulkProgress.currentId}` : ""}
            </Typography.Text>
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
              style={{ flex: 1, minWidth: 160, margin: 0 }}
            />
            <Tag color="success" style={{ marginInlineEnd: 0 }}>{bulkProgress.ok} updated</Tag>
            {bulkProgress.failed > 0 && <Tag color="error">{bulkProgress.failed} failed</Tag>}
          </div>
        )}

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
          scroll={{ x: 1250 }}
          pagination={false}
          locale={{
            emptyText: (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description={anyFilterActive ? "No alarms match these filters" : "No alarms yet"}
              >
                {anyFilterActive && <Button onClick={clearFilters}>Clear filters</Button>}
              </Empty>
            ),
          }}
          onRow={(r) => ({
            // Open the alarm's review page; not from the selection checkbox, and only when the
            // demo server has an event for it.
            onClick: (e) => {
              if (!r.event) return;
              if ((e.target as HTMLElement).closest(".ant-table-selection-column")) return;
              navigate(`/verify/${r.alarm.source_alarm_id}`);
            },
            title: r.event ? undefined : "No footage for this alarm, so it cannot be reviewed",
            style: { cursor: r.event ? "pointer" : "default", opacity: r.event ? 1 : 0.55 },
          })}
        />

        {/* Pager. */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
            flexWrap: "wrap",
            padding: "10px 16px",
            borderTop: `1px solid ${token.colorBorderSecondary}`,
          }}
        >
          <Typography.Text type="secondary">Page {pageIndex + 1}</Typography.Text>
          <Space size={8}>
            <Select
              size="small"
              variant="borderless"
              value={pageSize}
              options={PAGE_SIZES.map((n) => ({ value: n, label: `${n} per page` }))}
              onChange={(n: number) => {
                restart();
                setPageSize(n);
              }}
            />
            <Tooltip title="Previous page">
              <Button size="small" icon={<LeftOutlined />} disabled={pageIndex === 0 || loading} onClick={goPrevious} />
            </Tooltip>
            <Tooltip title="Next page">
              <Button size="small" icon={<RightOutlined />} disabled={!nextCursor || loading} onClick={goNext} />
            </Tooltip>
          </Space>
        </div>
      </Card>
    </PageContainer>
  );
}
