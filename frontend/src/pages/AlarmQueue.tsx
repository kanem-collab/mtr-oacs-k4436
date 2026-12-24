import {
  CloseOutlined,
  CommentOutlined,
  FileImageOutlined,
  PaperClipOutlined,
  SearchOutlined,
  SettingOutlined,
  ThunderboltFilled,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import {
  App,
  Button,
  ConfigProvider,
  Input,
  InputNumber,
  Popover,
  Progress,
  Skeleton,
  Space,
  Table,
  Tooltip,
  Typography,
  theme,
} from "antd";
import type { ColumnsType } from "antd/es/table/interface";
import dayjs, { type Dayjs } from "dayjs";
import { useCallback, useEffect, useMemo, useRef, useState, type Key, type CSSProperties, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { PageHead } from "../components/ListPage";
import {
  ApiError,
  BACKEND_ORIGIN,
  fetchAlarmFilters,
  fetchAlarms,
  fetchEvent,
  runEventSparkDetection,
  type AlarmFilterOptions,
  type AlarmQuery,
  type AlarmSummary,
  type EventView,
} from "../api";
import { ALARM_STATUS, formatQueueAiLabel, sparkDetectionFor, sparkTierColor } from "../constants";
import {
  clampEquipmentConfThreshold,
  getSavedEquipmentConfThreshold,
  saveEquipmentConfThreshold,
} from "../settings";
import { AddAlarmFilesModal } from "../components/AddAlarmFilesModal";
import { LabelStudioMark } from "../components/LabelStudioMark";
import { LabelStudioProjectSelect } from "../components/LabelStudioProjectSelect";
import { TablePager } from "../components/TablePager";
import { useLabelStudioProjects } from "../hooks/useLabelStudioProjects";
import { FilterBar, type FilterField } from "./alarmQueue/FilterBar";
import { EmptyState } from "./alarmQueue/EmptyState";
import { alarmPath, saveReviewList } from "./verification/reviewList";
import { useThemeMode } from "../main";
import { useCan, useMyLines } from "../me";
import "./alarmQueue.css";

/** The filters always on show; the rest open from "More filters". */
const BASIC_FILTERS = ["line", "train", "date"];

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
type ListFilter = "line" | "train" | "fault_type" | "fault_section" | "track" | "grade" | "status" | "context_label";


/** The AI tier's antd colour name as a hex colour. */
const TIER_HEX: Record<string, string> = { red: "#f5222d", orange: "#fa8c16", gold: "#fadb14" };

/** OPMS fault grades, 1 the worst. */
const GRADE_HEX: Record<string, string> = { "1": "#f5222d", "2": "#fa8c16", "3": "#fadb14" };

const statusLabel = (s: string) => ALARM_STATUS[s]?.text ?? s;
const options = (values: string[], label: (v: string) => string = (v) => v) =>
  values.map((v) => ({ value: v, label: label(v) }));
const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err));

/** The demo event for an alarm, or null when the demo server has none. */
async function eventForAlarm(alarm: AlarmSummary): Promise<EventView | null> {
  try {
    return await fetchEvent(alarm.source_alarm_id);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

/** The alarm's camera still, or a placeholder; hovering it shows the still larger. */
function Thumb({ url }: { url: string | null }) {
  const [failed, setFailed] = useState(false);
  const src = url && !failed ? `${BACKEND_ORIGIN}${url}` : null;
  const box = (
    <div className="aq-thumb">
      {src ? (
        <img src={src} alt="" loading="lazy" onError={() => setFailed(true)} />
      ) : (
        <FileImageOutlined style={{ fontSize: 13, opacity: 0.35 }} />
      )}
    </div>
  );
  if (!src) return box;
  return (
    <Popover
      placement="right"
      arrow={false}
      mouseEnterDelay={0.4}
      styles={{ body: { padding: 4 } }}
      content={<img src={src} alt="" className="aq-preview" />}
    >
      {box}
    </Popover>
  );
}

/** Text on a soft tint of a colour: status, AI result and grade. */
function Pill({ color, children }: { color: string; children: ReactNode }) {
  return (
    <span className="aq-pill" style={{ "--aq-c": color } as CSSProperties}>
      {children}
    </span>
  );
}

interface BulkProgressState {
  kind: "equipment" | "spark";
  total: number;
  processed: number;
  ok: number;
  failed: number;
  currentId: string | null;
}

/**
 * The class that drives the reloading line (alarmQueue.css). The line creeps while the answer is
 * awaited, then fills to the end once it is here, then vanishes from the back.
 */
function useLoadingWire(loading: boolean): string {
  const [phase, setPhase] = useState<"idle" | "loading" | "done" | "gone">("idle");
  useEffect(() => {
    if (!loading) {
      setPhase((p) => (p === "loading" ? "done" : p));
      return;
    }
    // Back to empty for one frame, so the line starts again from the left.
    setPhase("idle");
    const frame = requestAnimationFrame(() => setPhase("loading"));
    return () => cancelAnimationFrame(frame);
  }, [loading]);
  useEffect(() => {
    if (phase !== "done" && phase !== "gone") return;
    // A little longer than each step's CSS transition, so that the step is seen to finish.
    const timer = setTimeout(() => setPhase(phase === "done" ? "gone" : "idle"), 550);
    return () => clearTimeout(timer);
  }, [phase]);
  return `aq-wire-${phase}`;
}

export function AlarmQueue() {
  const navigate = useNavigate();
  const { message } = App.useApp();
  const labelStudio = useLabelStudioProjects();
  const { token } = theme.useToken();
  const { dark } = useThemeMode();

  const [filterOptions, setFilterOptions] = useState<AlarmFilterOptions | null>(null);
  // Starts on the lines the user covers; they can widen it like any other filter.
  const myLines = useMyLines();
  const [filters, setFilters] = useState<Filters>(() => (myLines.length ? { line: myLines } : {}));
  const [range, setRange] = useState<[Dayjs | null, Dayjs | null] | null>(null);
  // What is typed in the search box; it reaches the query once typing pauses.
  const [searchText, setSearchText] = useState("");

  const [rows, setRows] = useState<QueueRow[]>([]);
  // True until the first page arrives, so the empty state never shows before the loader.
  const [loading, setLoading] = useState(true);
  const [loadedOnce, setLoadedOnce] = useState(false);
  const wire = useLoadingWire(loadedOnce && loading);
  const [error, setError] = useState<string | null>(null);
  const [pageSize, setPageSize] = useState(20);
  // The backend pages by cursor: cursors[i] opens page i + 1 (undefined for the first page).
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]);
  const [pageIndex, setPageIndex] = useState(0);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  // Alarms matching the filters, on every page.
  const [total, setTotal] = useState(0);
  // Ignores answers to a request that a newer one has replaced.
  const requestSeq = useRef(0);

  const canRunAi = useCan("ml.run");
  const canImport = useCan("data.import");
  const [filesFor, setFilesFor] = useState<AlarmSummary | null>(null);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);
  const [bulkRunning, setBulkRunning] = useState<"equipment" | "spark" | null>(null);
  const [bulkProgress, setBulkProgress] = useState<BulkProgressState | null>(null);
  const [equipmentConfThreshold, setEquipmentConfThreshold] = useState(getSavedEquipmentConfThreshold);
  const [savedEquipmentConfThreshold, setSavedEquipmentConfThreshold] = useState(getSavedEquipmentConfThreshold);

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
      setTotal(page.total);
    } catch (err) {
      if (seq === requestSeq.current) setError(errorText(err));
    } finally {
      if (seq === requestSeq.current) {
        setLoading(false);
        setLoadedOnce(true);
      }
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
  useEffect(() => {
    const wanted = searchText.trim() || undefined;
    if (wanted === filters.search) return;
    const timer = window.setTimeout(() => setFilter("search", wanted), 300);
    return () => window.clearTimeout(timer);
  }, [searchText, filters.search]);

  const goNext = () => {
    if (!nextCursor) return;
    setCursors((c) => [...c.slice(0, pageIndex + 1), nextCursor]);
    setPageIndex((i) => i + 1);
  };
  const goPrevious = () => setPageIndex((i) => Math.max(0, i - 1));

  /**
   * Opens an alarm's review page, saving this page's alarms (in order, with the query, where the
   * page starts, the total and the next page's cursor) so Previous and Next there walk the queue
   * as shown here.
   */
  const openAlarm = ({ alarm, event }: (typeof rows)[number]) => {
    saveReviewList({
      query,
      offset: pageIndex * pageSize,
      total,
      cursor: nextCursor,
      items: rows.map((row) => ({ alarm: row.alarm, reviewable: Boolean(row.event) })),
    });
    navigate(alarmPath({ alarm, reviewable: Boolean(event) }), { state: { alarm } });
  };

  // The AI runs on demo events, so only selected alarms that have one can be sent.
  const selectedEventIds = rows
    .filter((r) => r.event && selectedRowKeys.includes(r.alarm.id))
    .map((r) => r.event!.event_id);
  const equipmentConfDirty =
    Math.round(equipmentConfThreshold * 100) !== Math.round(savedEquipmentConfThreshold * 100);
  const saveEquipmentConfidence = () => {
    const saved = saveEquipmentConfThreshold(equipmentConfThreshold);
    setEquipmentConfThreshold(saved);
    setSavedEquipmentConfThreshold(saved);
    message.success(`Saved OHL confidence at ${Math.round(saved * 100)}%`);
  };
  const bulkProgressPercent = bulkProgress?.total
    ? Math.round((bulkProgress.processed / bulkProgress.total) * 100)
    : 0;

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



  /** The OHL equipment found near the spark, as plain text. */
  const ohlText = (event: EventView) => {
    const d = event.equipment_detection;
    if (d.status === "not_analyzed") return <span className="aq-muted">Not run</span>;
    if (d.status === "error") {
      return (
        <Tooltip title={d.error ?? "OHL detection failed"}>
          <span style={{ color: token.colorError }}>Failed</span>
        </Tooltip>
      );
    }
    const names = [
      ...new Set(
        [d.sides.left, d.sides.right].flatMap((side) =>
          (side?.segments ?? []).map((seg) => seg.class_name).filter(Boolean),
        ),
      ),
    ];
    const max = Math.max(d.summary.max_confidence, d.summary.max_neutral_confidence ?? 0) * 100;
    const tip = [
      `${d.summary.segment_count} segment(s)`,
      `${d.summary.box_count + (d.summary.neutral_box_count ?? 0)} box(es)`,
      `max ${max.toFixed(0)}%`,
      d.confidence_threshold == null ? null : `threshold ${Math.round(d.confidence_threshold * 100)}%`,
    ]
      .filter(Boolean)
      .join(" · ");
    return (
      <Tooltip title={tip}>
        {names.length ? (
          <span className="aq-ellipsis">{names.join(", ")}</span>
        ) : d.summary.detected ? (
          <span>Detected</span>
        ) : (
          <span className="aq-muted">None</span>
        )}
      </Tooltip>
    );
  };

  /** The AI's confidence in its result, or null when it found no spark or has not run. */
  const sparkConf = (r: QueueRow): number | null => {
    if (!r.event) return null;
    const spark = sparkDetectionFor(r.event);
    if (spark.status !== "analyzed" || !spark.summary.detected) return null;
    return spark.summary.peak_tier_conf ?? spark.summary.max_spark_conf;
  };

  // Sorting is within the page shown: the backend pages by time, newest first.
  const sortHint = { title: "Sorts the alarms on this page" };
  const byNullable = (a: number | null, b: number | null) =>
    (a ?? Number.NEGATIVE_INFINITY) - (b ?? Number.NEGATIVE_INFINITY);

  const columns: ColumnsType<QueueRow> = [
    {
      title: "Alarm",
      key: "alarm",
      width: 230,
      sorter: (a, b) => dayjs(a.alarm.occurred_at).valueOf() - dayjs(b.alarm.occurred_at).valueOf(),
      showSorterTooltip: sortHint,
      render: (_, r) => {
        const at = dayjs(r.alarm.occurred_at);
        return (
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <Thumb key={r.alarm.thumbnail_url} url={r.alarm.thumbnail_url} />
            <div style={{ minWidth: 0 }}>
              <div className="aq-id">{r.alarm.source_alarm_id}</div>
              <Tooltip title={at.format("dddd D MMMM YYYY, HH:mm:ss")} placement="bottomLeft">
                <div className="aq-sub">{at.format("D MMM, HH:mm")}</div>
              </Tooltip>
            </div>
          </div>
        );
      },
    },
    {
      title: "Line",
      key: "line",
      width: 170,
      render: (_, r) => (
        <div>
          <div>{lineName(r.alarm.line_code)}</div>
          <div className="aq-sub">
            Train {r.alarm.train_no}
          </div>
        </div>
      ),
    },
    {
      title: "Station",
      key: "station",
      width: 140,
      render: (_, r) => r.alarm.station ? <span className="aq-muted-strong">{r.alarm.station}</span> : <span className="aq-muted">—</span>,
    },
    {
      title: "Next Station",
      key: "next_station",
      width: 140,
      render: (_, r) => r.alarm.next_station ? <span className="aq-muted-strong">{r.alarm.next_station}</span> : <span className="aq-muted">—</span>,
    },
    {
      title: "Direction",
      key: "track",
      width: 90,
      render: (_, r) => {
        const directionMap: Record<string, string> = {
          "UP": "Up",
          "DN": "Down",
        };
        const displayText = r.alarm.track ? directionMap[r.alarm.track] || r.alarm.track : null;
        return displayText ? <span className="aq-muted-strong">{displayText}</span> : <span className="aq-muted">—</span>;
      },
    },
    {
      title: "Chainage (m)",
      key: "chainage",
      width: 100,
      sorter: (a, b) => byNullable(a.alarm.chainage, b.alarm.chainage),
      showSorterTooltip: sortHint,
      render: (_, r) => r.alarm.chainage != null ? <span className="aq-num">{Number(r.alarm.chainage).toFixed(0)}</span> : <span className="aq-muted">—</span>,
    },
    {
      title: "Speed (km/h)",
      key: "speed",
      width: 110,
      sorter: (a, b) => byNullable(a.alarm.speed, b.alarm.speed),
      showSorterTooltip: sortHint,
      render: (_, r) => r.alarm.speed != null ? <span className="aq-num">{Number(r.alarm.speed).toFixed(1)}</span> : <span className="aq-muted">—</span>,
    },
    {
      title: "Fault",
      key: "fault",
      width: 160,
      sorter: (a, b) => byNullable(a.alarm.fault_value, b.alarm.fault_value),
      showSorterTooltip: sortHint,
      render: (_, r) =>
        r.alarm.fault_type ? (
          <div>
            <div>{r.alarm.fault_type}</div>
            <div className="aq-sub aq-num" style={{ display: "flex", alignItems: "center", gap: 6 }}>
              {r.alarm.fault_value !== null && (
                <span>
                  {r.alarm.fault_value}
                  {r.alarm.fault_unit ? ` ${r.alarm.fault_unit}` : ""}
                </span>
              )}
              {r.alarm.grade && (
                <Pill color={GRADE_HEX[r.alarm.grade] ?? "#8c8c8c"}>
                  Grade {r.alarm.grade}
                </Pill>
              )}
            </div>
          </div>
        ) : (
          <span className="aq-muted">—</span>
        ),
    },
    {
      title: "AI result",
      key: "ai",
      width: 230,
      sorter: (a, b) => byNullable(sparkConf(a), sparkConf(b)),
      showSorterTooltip: sortHint,
      render: (_, r) => {
        if (!r.event) return <span className="aq-muted">Not analysed</span>;
        const spark = sparkDetectionFor(r.event);
        const label = formatQueueAiLabel(r.event);
        if (spark.status === "not_analyzed") return <span className="aq-muted">Not run</span>;
        if (spark.status === "error") {
          return (
            <Tooltip title={spark.error ?? "Spark detection failed"}>
              <Pill color={token.colorError}>Failed</Pill>
            </Tooltip>
          );
        }
        const conf = sparkConf(r);
        const hex = conf !== null ? TIER_HEX[sparkTierColor(spark.summary.peak_tier)] ?? "#bfbfbf" : "#d9d9d9";
        return (
          <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
            <Tooltip title={label} placement="topLeft">
              <span style={{ minWidth: 0 }}>
                {conf !== null ? (
                  <Pill color={hex}>
                    <span className="aq-ellipsis">{label}</span>
                  </Pill>
                ) : (
                  <span className="aq-ellipsis">{label}</span>
                )}
              </span>
            </Tooltip>
            {conf !== null && <span className="aq-sub aq-num" style={{ marginInlineStart: "auto" }}>{Math.round(conf * 100)}%</span>}
          </div>
        );
      },
    },
    {
      title: "OHL",
      key: "ohl",
      width: 160,
      render: (_, r) => (r.event ? ohlText(r.event) : <span className="aq-muted">—</span>),
    },
    {
      title: "Status",
      key: "status",
      width: 120,
      render: (_, r) => {
        const st = ALARM_STATUS[r.alarm.verification_status];
        return <Pill color={st?.color ?? "#8c8c8c"}>{statusLabel(r.alarm.verification_status)}</Pill>;
      },
    },
    {
      title: "Remarks",
      key: "notes",
      width: 80,
      align: "right",
      render: (_, r) =>
        r.event && r.event.comments.length > 0 ? (
          <Tooltip title={`${r.event.comments.length} note${r.event.comments.length === 1 ? "" : "s"}`}>
            <span className="aq-sub aq-num" style={{ display: "inline-flex", gap: 4, alignItems: "center" }}>
              <CommentOutlined />
              {r.event.comments.length}
            </span>
          </Tooltip>
        ) : null,
    },
  ];

  const onlySelected =
    (selectedRowKeys.length === 1 && rows.find((r) => r.alarm.id === selectedRowKeys[0])?.alarm) || null;
  const selectedWithoutEvent = selectedRowKeys.length - selectedEventIds.length;

  const isSet = (v: unknown) => (Array.isArray(v) ? v.length > 0 : v !== undefined && v !== null);
  const anyFilterActive = Object.values(filters).some(isSet) || Boolean(range?.[0] || range?.[1]);
  const clearFilters = () => {
    restart();
    setFilters({});
    setRange(null);
    setSearchText("");
  };

  const listField = (key: ListFilter, label: string, opts: { value: string; label: string }[]): FilterField => ({
    key,
    label,
    kind: "multi",
    options: opts,
    value: filters[key] ?? [],
  });
  const filterFields: FilterField[] = [
    listField(
      "line",
      "Line",
      (filterOptions?.lines ?? []).map((l) => ({ value: l.code, label: l.name })),
    ),
    listField("train", "Train", trainOptions),
    {
      key: "date",
      label: "Date",
      kind: "date",
      value: range,
      min: filterOptions?.earliest ? dayjs(filterOptions.earliest) : undefined,
      max: filterOptions?.latest ? dayjs(filterOptions.latest) : undefined,
    },
    listField("fault_type", "Fault type", options(filterOptions?.fault_types ?? [])),
    listField("fault_section", "Section", options(filterOptions?.fault_sections ?? [])),
    listField("track", "Track", options(filterOptions?.tracks ?? [])),
    listField("grade", "Grade", options(filterOptions?.grades ?? [])),
    {
      ...listField(
        "status",
        "Status",
        (filterOptions?.verification_statuses ?? Object.keys(ALARM_STATUS)).map((s) => ({ value: s, label: statusLabel(s) })),
      ),
      // One status is what the tabs show; several match no tab.
      shownElsewhere: filters.status?.length === 1,
    },
    listField("context_label", "Context", options(filterOptions?.context_labels ?? [])),
    {
      key: "media_complete",
      label: "Media",
      kind: "single",
      options: [
        { value: "true", label: "Complete" },
        { value: "false", label: "Incomplete" },
      ],
      value: filters.media_complete === undefined ? undefined : String(filters.media_complete),
    },
  ];

  // The tabs and the Status filter share one setting; several statuses picked in the filter match no tab.
  const statusTab = !filters.status?.length ? "all" : filters.status.length === 1 ? filters.status[0] : null;
  const statusTabs = ["all", ...(filterOptions?.verification_statuses ?? Object.keys(ALARM_STATUS))];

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
          <Button type="primary" disabled={!equipmentConfDirty || !!bulkRunning} onClick={saveEquipmentConfidence}>
            Save
          </Button>
        </Space>
      </div>
    </Space>
  );

  // Opens the project chosen in Settings, else Label Studio's home page.
  const labelStudioHref =
    labelStudio.openUrl ?? (labelStudio.catalog?.label_studio_url || "http://192.168.50.214:8081");
  const labelStudioProject = labelStudio.selectedProject?.title ?? null;

  return (
    <PageContainer pageHeaderRender={false}>
      <PageHead
        title="Alarm Queue"
        lede={
          <>
            OPMS arcing alarms, triaged by the AI. A flash away from the pantograph–contact-wire
            contact point is a false alarm. Click an alarm to review it.
          </>
        }
        extra={
          <Space size={8} wrap>
            <Popover trigger="click" placement="bottomRight" arrow={false} title="Queue settings" content={settingsPanel}>
              <Button icon={<SettingOutlined />}>Settings</Button>
            </Popover>
            <Tooltip
              title={
                labelStudioProject
                  ? `Open ${labelStudioProject} in Label Studio. Change the project in Settings.`
                  : "Open Label Studio. Choose a project in Settings."
              }
            >
              <Button
                href={labelStudioHref}
                target="_blank"
                rel="noreferrer"
                icon={<LabelStudioMark size={14} />}
                style={{ maxWidth: 260 }}
              >
                <span className="aq-ellipsis">
                  Label Studio
                  {labelStudioProject && (
                    <span style={{ color: token.colorTextTertiary }}> · {labelStudioProject}</span>
                  )}
                </span>
              </Button>
            </Tooltip>
          </Space>
        }
      />

      <div className={`aq-surface${dark ? " aq-dark" : ""}`} style={{ background: token.colorBgContainer, borderColor: token.colorBorderSecondary }}>
        {/* Status tabs. */}
        <div className="aq-tabs-row" style={{ borderColor: token.colorSplit }}>
          <div className="aq-tabs" role="tablist">
            {statusTabs.map((s) => (
              <button
                key={s}
                type="button"
                role="tab"
                aria-selected={statusTab === s}
                className={`aq-tab${statusTab === s ? " aq-tab-on" : ""}`}
                style={{ "--aq-c": ALARM_STATUS[s]?.color ?? token.colorPrimary } as CSSProperties}
                onClick={() => setFilter("status", s === "all" ? undefined : [s])}
              >
                {s === "all" ? "All alarms" : statusLabel(s)}
              </button>
            ))}
          </div>
        </div>

        {/* Free-text search narrows whatever the filters pick. */}
        <FilterBar
          search={
            <Input
              allowClear
              prefix={<SearchOutlined style={{ color: token.colorTextTertiary }} />}
              placeholder="Search alarm ID, station, section or train"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              maxLength={64}
              aria-label="Search alarms by ID, station, next station, section or train"
              className="aq-search"
            />
          }
          basic={BASIC_FILTERS}
          fields={filterFields}
          onMulti={(key, v) => setFilter(key as ListFilter, v)}
          onSingle={(key, v) => setFilter("media_complete", v === undefined ? undefined : v === "true")}
          onDate={(_, v) => {
            restart();
            setRange(v);
          }}
          onClearAll={clearFilters}
        />

        {bulkProgress && (
          <div className="aq-progress-row" style={{ borderColor: token.colorSplit }}>
            <ThunderboltFilled style={{ color: token.colorPrimary }} />
            <span>
              {bulkProgress.kind === "spark" ? "AI detection" : "OHL detection"}
              {bulkRunning === bulkProgress.kind ? " running" : " complete"}
            </span>
            <span className="aq-sub aq-num">
              {bulkProgress.processed} of {bulkProgress.total}
              {bulkProgress.failed > 0 ? ` · ${bulkProgress.failed} failed` : ""}
              {bulkProgress.currentId ? ` · ${bulkProgress.currentId}` : ""}
            </span>
            <Progress
              percent={bulkProgressPercent}
              showInfo={false}
              size="small"
              status={bulkProgress.failed > 0 ? "exception" : "active"}
              style={{ flex: 1, margin: 0, maxWidth: 320 }}
            />
          </div>
        )}

        {error && (
          <div className="aq-error-row" style={{ color: token.colorError, borderColor: token.colorSplit }}>
            Could not load alarms: {error}
            <Button size="small" onClick={() => void load()}>
              Try again
            </Button>
          </div>
        )}

        <ConfigProvider
          theme={{
            components: {
              Table: {
                headerBg: token.colorPrimaryBg,
                headerColor: token.colorTextSecondary,
                headerSplitColor: "transparent",
                headerSortActiveBg: token.colorPrimaryBg,
                headerSortHoverBg: token.colorPrimaryBgHover,
                borderColor: token.colorSplit,
                rowHoverBg: token.colorFillQuaternary,
                rowSelectedBg: token.colorPrimaryBg,
                rowSelectedHoverBg: token.colorPrimaryBgHover,
                bodySortBg: "transparent",
                cellPaddingBlock: 10,
                cellPaddingInline: 12,
                headerBorderRadius: 0,
                fontSize: 13,
              },
            },
          }}
        >
          <span className="aq-sr-only" role="status">
            {loading ? "Loading alarms" : ""}
          </span>
          <Table<QueueRow>
            className={`aq-table ${wire}${loadedOnce && loading ? " aq-reloading" : ""}`}
            style={{ "--aq-accent": token.colorPrimary } as CSSProperties}
            aria-busy={loading}
            sticky
            rowKey={(r) => r.alarm.id}
            // A selection is for running AI and for adding files.
            rowSelection={!canRunAi && !canImport ? undefined : {
              selectedRowKeys,
              preserveSelectedRowKeys: true,
              onChange: setSelectedRowKeys,
              columnWidth: 44,
            }}
            columns={columns}
            dataSource={rows}
            // The first load shows skeleton rows instead; later loads fade the rows and fill the wire.
            scroll={{ x: 1180 }}
            pagination={false}
            locale={{
              emptyText: !loadedOnce ? (
                <div style={{ padding: "4px 12px" }}>
                  {Array.from({ length: 8 }, (_, i) => (
                    <div key={i} style={{ display: "flex", alignItems: "center", gap: 12, padding: "10px 0" }}>
                      <Skeleton.Button active size="small" style={{ width: 48, height: 32 }} />
                      <Skeleton active title={false} paragraph={{ rows: 1, width: `${40 + ((i * 17) % 45)}%` }} />
                    </div>
                  ))}
                </div>
              ) : loading ? (
                <div style={{ height: 160 }} />
              ) : (
                <EmptyState filtered={anyFilterActive} />
              ),
            }}
            onRow={(r) => ({
              // Open the alarm, but not from the selection checkbox.
              onClick: (e) => {
                if ((e.target as HTMLElement).closest(".ant-table-selection-column")) return;
                openAlarm(r);
              },
              onKeyDown: (e) => {
                if (e.key === "Enter" && e.target === e.currentTarget) openAlarm(r);
              },
              tabIndex: 0,
              className: "aq-row aq-clickable",
            })}
          />
        </ConfigProvider>

        <TablePager
          page={pageIndex + 1}
          pageSize={pageSize}
          total={total}
          rowCount={rows.length}
          noun="alarms"
          loading={loading}
          hasNext={Boolean(nextCursor)}
          onPrevious={goPrevious}
          onNext={goNext}
          onPageSizeChange={(n) => {
            restart();
            setPageSize(n);
          }}
        />
      </div>

      <AddAlarmFilesModal alarm={filesFor} onClose={() => setFilesFor(null)} onAdded={() => void load()} />

      {/* Floating bar for the selected alarms. */}
      <div className={`aq-bulk-dock${selectedRowKeys.length ? " aq-open" : ""}`}>
        <div className="aq-bulk" aria-hidden={!selectedRowKeys.length}>
          <span className="aq-num" style={{ fontWeight: 500 }}>
            {selectedRowKeys.length} selected
          </span>
          {canRunAi && selectedWithoutEvent > 0 && (
            <span style={{ opacity: 0.6, fontSize: 12 }}>{selectedWithoutEvent} without AI support skipped</span>
          )}
          <span className="aq-bulk-sep" />
          {canRunAi && (
            <button
              type="button"
              className="aq-bulk-btn"
              disabled={!selectedEventIds.length || !!bulkRunning}
              onClick={runSelectedSparkDetection}
            >
              <ThunderboltFilled />
              {bulkRunning === "spark" ? "Running…" : "Run AI detection"}
            </button>
          )}
          {canImport && onlySelected && !onlySelected.media_complete && (
            <button
              type="button"
              className="aq-bulk-btn"
              disabled={!!bulkRunning}
              onClick={() => setFilesFor(onlySelected)}
            >
              <PaperClipOutlined /> Attach Media
            </button>
          )}
          <button
            type="button"
            className="aq-bulk-btn aq-bulk-icon"
            aria-label="Clear selection"
            disabled={!!bulkRunning}
            onClick={() => setSelectedRowKeys([])}
          >
            <CloseOutlined />
          </button>
        </div>
      </div>
    </PageContainer>
  );
}
