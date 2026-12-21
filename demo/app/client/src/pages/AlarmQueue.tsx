import {
  CheckOutlined,
  CloseOutlined,
  CommentOutlined,
  DeleteOutlined,
  DownOutlined,
  EllipsisOutlined,
  EyeOutlined,
  EditOutlined,
  TagOutlined,
  ExperimentOutlined,
  ExportOutlined,
  ReloadOutlined,
  RightOutlined,
  SettingOutlined,
  ThunderboltFilled,
  VideoCameraOutlined,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import {
  App,
  Badge,
  Button,
  Card,
  Divider,
  Dropdown,
  Col,
  DatePicker,
  Input,
  Modal,
  InputNumber,
  Popconfirm,
  Popover,
  Progress,
  Row,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  theme,
  Tooltip,
  Typography,
} from "antd";
import type { ColumnsType, TablePaginationConfig } from "antd/es/table/interface";
import dayjs from "dayjs";
import { useCallback, useEffect, useRef, useState, type Key, type MouseEvent, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import {
  deleteEvent,
  fetchEvents,
  fetchVlmStatus,
  mediaUrl,
  runEventEquipmentDetection,
  runEventSparkDetection,
  runEventVlm,
  submitVerdict,
  verdictSuccessMessage,
  type EventQuery,
  type EventView,
  type IncorrectReason,
  type VlmStatus,
} from "../api";
import {
  formatQueueAiLabel,
  HUMAN_LABELS,
  MODEL_LABELS,
  NON_ALERT_AI_LABELS,
  sparkDetectionFor,
  sparkTierColor,
} from "../constants";
import {
  clampEquipmentConfThreshold,
  getSavedEquipmentConfThreshold,
  saveEquipmentConfThreshold,
} from "../settings";
import { useReviewer } from "../main";
import { aiDetectionPayloads, queueMarkFor, type QueueMark } from "./queueVerdict";
import { LabelStudioProjectSelect } from "../components/LabelStudioProjectSelect";
import { useLabelStudioProjects } from "../hooks/useLabelStudioProjects";

const { RangePicker } = DatePicker;

const MARK_TAG: Record<QueueMark, { color: string; text: string }> = {
  none: { color: "default", text: "No detections" },
  pending: { color: "default", text: "Pending" },
  partial: { color: "processing", text: "Partly reviewed" },
  correct: { color: "success", text: "Correct" },
  incorrect: { color: "error", text: "Incorrect" },
  mixed: { color: "warning", text: "Mixed" },
};

/** Undo toast: what was deleted on the left and an Undo button on the right, with a line along the bottom that runs out with the timer. */
function UndoToastBody({
  title,
  detail,
  seconds,
  onUndo,
}: {
  title: string;
  detail: string;
  seconds: number;
  onUndo: () => void;
}) {
  const { token } = theme.useToken();
  return (
    <div style={{ position: "relative", overflow: "hidden", borderRadius: 14, background: token.colorBgElevated }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "12px 14px 15px 12px" }}>
        <div
          style={{
            width: 38,
            height: 38,
            borderRadius: 10,
            background: "rgba(207, 19, 34, 0.09)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            flexShrink: 0,
          }}
        >
          <DeleteOutlined style={{ fontSize: 16, color: "#cf1322" }} />
        </div>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 14, fontWeight: 600, lineHeight: "19px", color: "#1f1f1f" }}>{title}</div>
          {detail && (
            <div
              style={{
                fontSize: 12.5,
                lineHeight: "17px",
                color: "#8c8c8c",
                whiteSpace: "nowrap",
                overflow: "hidden",
                textOverflow: "ellipsis",
              }}
            >
              {detail}
            </div>
          )}
        </div>
        <Button onClick={onUndo} style={{ fontWeight: 600, borderRadius: 8 }}>
          Undo
        </Button>
      </div>
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 3, background: "rgba(128,128,128,0.15)" }}>
        <div
          style={{
            height: "100%",
            background: "#1677ff",
            transformOrigin: "left",
            animation: `queue-undo-bar ${seconds}s linear forwards`,
          }}
        />
      </div>
    </div>
  );
}

/** A 22px-tall control (switch / pill button) with a caption underneath; every cell is the same width. */
function CaptionedControl({ caption, children }: { caption: string; children: ReactNode }) {
  return (
    <div
      style={{
        width: 104,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 6,
      }}
    >
      <div style={{ height: 22, display: "flex", alignItems: "center", justifyContent: "center" }}>
        {children}
      </div>
      <Typography.Text type="secondary" style={{ fontSize: 12, lineHeight: "16px", whiteSpace: "nowrap" }}>
        {caption}
      </Typography.Text>
    </div>
  );
}

/** A filter control with a small label above it. */
function FilterField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <Typography.Text type="secondary" style={{ fontSize: 12, display: "block", marginBottom: 4 }}>
        {label}
      </Typography.Text>
      {children}
    </div>
  );
}

/** Left and right camera clips for one alarm, loaded only when the row is expanded. */
function QueueVideos({ event }: { event: EventView }) {
  const sides = [
    { label: "Left camera", src: event.assets?.left_mp4?.exists ? event.left_mp4 : null, poster: event.left_jpg },
    { label: "Right camera", src: event.assets?.right_mp4?.exists ? event.right_mp4 : null, poster: event.right_jpg },
  ];
  return (
    <Row gutter={[16, 16]} style={{ padding: "4px 0" }}>
      {sides.map((s) => (
        <Col xs={24} md={12} key={s.label}>
          <Card
            size="small"
            title={s.label}
            styles={{ body: { padding: 8 } }}
          >
            <div
              style={{
                aspectRatio: "16 / 9",
                background: s.src ? "#000" : "rgba(128, 128, 128, 0.08)",
                border: s.src ? undefined : "1px dashed rgba(128, 128, 128, 0.35)",
                borderRadius: 6,
                overflow: "hidden",
              }}
            >
              {s.src ? (
                <video
                  src={mediaUrl(s.src)}
                  poster={s.poster ? mediaUrl(s.poster) : undefined}
                  controls
                  preload="metadata"
                  style={{ width: "100%", height: "100%", objectFit: "contain", display: "block" }}
                />
              ) : (
                <div
                  style={{
                    height: "100%",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    flexDirection: "column",
                    gap: 6,
                    color: "rgba(128, 128, 128, 0.9)",
                    fontSize: 13,
                  }}
                >
                  <VideoCameraOutlined style={{ fontSize: 22 }} />
                  No video for this side
                </div>
              )}
            </div>
          </Card>
        </Col>
      ))}
    </Row>
  );
}

/** What the reviewer wants done in Label Studio, matching the three things the ticket allows. */
const INCORRECT_OPTIONS: {
  value: IncorrectReason;
  title: string;
  hint: string;
  icon: ReactNode;
  accent: string;
  tint: string;
}[] = [
  {
    value: "wrong_box",
    title: "Edit the box",
    hint: "Right spot, but the box needs moving or resizing.",
    icon: <EditOutlined />,
    accent: "#1677ff",
    tint: "#e6f4ff",
  },
  {
    value: "wrong_class",
    title: "Change the class",
    hint: "Keep the box and change (or clear) its class.",
    icon: <TagOutlined />,
    accent: "#fa8c16",
    tint: "#fff7e6",
  },
  {
    value: "false_positive",
    title: "Delete the box",
    hint: "Nothing is there. Remove the box and submit with no label.",
    icon: <DeleteOutlined />,
    accent: "#ff4d4f",
    tint: "#fff1f0",
  },
];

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
  const { message, modal, notification } = App.useApp();
  const { reviewer } = useReviewer();
  const [markingId, setMarkingId] = useState<string | null>(null);
  const [incorrectFor, setIncorrectFor] = useState<EventView | null>(null);
  const [incorrectReason, setIncorrectReason] = useState<IncorrectReason | null>(null);
  // Alarms the user deleted but that can still be undone (hidden from the table, not yet deleted on the server).
  const [hiddenIds, setHiddenIds] = useState<Set<string>>(new Set());
  const pendingDeletes = useRef(new Map<string, { ids: string[]; timer: number }>());
  const labelStudio = useLabelStudioProjects();
  const [data, setData] = useState<EventView[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [sort, setSort] = useState<{ field: string; order: string }>({
    field: "sort_key",
    order: "descend",
  });

  const [filters, setFilters] = useState<EventQuery>({});
  const [searchText, setSearchText] = useState("");
  const [queueView, setQueueView] = useState<"all" | "non-alerts">("all");
  const [vlm, setVlm] = useState<VlmStatus | null>(null);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);
  const [bulkRunning, setBulkRunning] = useState<"vlm" | "equipment" | "spark" | "delete" | null>(
    null,
  );
  const [bulkProgress, setBulkProgress] = useState<BulkProgressState | null>(null);
  const [equipmentConfThreshold, setEquipmentConfThreshold] = useState(
    getSavedEquipmentConfThreshold,
  );
  const [savedEquipmentConfThreshold, setSavedEquipmentConfThreshold] = useState(
    getSavedEquipmentConfThreshold,
  );
  const pollRef = useRef<number | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    return fetchEvents({
      ...filters,
      page,
      pageSize,
      sortField: sort.field,
      sortOrder: sort.order,
    })
      .then((res) => {
        setData(res.items);
        setTotal(res.total);
      })
      .finally(() => setLoading(false));
  }, [filters, page, pageSize, sort]);

  useEffect(() => {
    void load();
  }, [load]);

  const [refreshing, setRefreshing] = useState(false);
  const refresh = async () => {
    setRefreshing(true);
    // Keep the loader on screen long enough to read, even when the API answers instantly.
    await Promise.all([load(), new Promise((r) => setTimeout(r, 450))]);
    setRefreshing(false);
  };

  /** Mark every AI detection on the event correct or incorrect, then refresh that row. */
  const markEvent = async (
    ev: EventView,
    verdict: "correct" | "incorrect",
    reason: IncorrectReason | null = null,
  ) => {
    const dets = aiDetectionPayloads(ev);
    if (!dets.length) {
      message.warning("This alarm has no AI detections to mark. Run spark detection first.");
      return;
    }
    // Open the Label Studio tab now, while the click is still fresh; browsers block pop-ups opened after an await.
    const lsTab = verdict === "incorrect" ? window.open("about:blank", "_blank") : null;
    if (lsTab) {
      // The clip takes a while to prepare; show that instead of an empty tab.
      try {
        lsTab.document.title = "Opening Label Studio…";
        lsTab.document.body.style.cssText =
          "margin:0;height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;font-family:system-ui,sans-serif;color:#555;background:#fafafa";
        lsTab.document.body.innerHTML =
          '<style>@keyframes s{to{transform:rotate(360deg)}}</style>' +
          '<div style="width:34px;height:34px;border:3px solid #dde6f5;border-top-color:#1677ff;border-radius:50%;animation:s .9s linear infinite"></div>' +
          '<div style="font-size:16px;font-weight:600;color:#222">Preparing the Label Studio task…</div>' +
          '<div style="font-size:13px">This can take up to 30 seconds. This tab will open the task by itself.</div>';
      } catch {
        /* a blocked tab just stays blank */
      }
    }
    setMarkingId(ev.event_id);
    try {
      let current = ev;
      for (const d of dets) {
        current = await submitVerdict(ev.event_id, verdict, reviewer || "oacs", d, {
          labelStudioProjectId: labelStudio.projectId,
          totalAiDetections: dets.length,
          incorrectReason: verdict === "incorrect" ? reason : null,
        });
      }
      setData((rows) => rows.map((r) => (r.event_id === current.event_id ? current : r)));
      if (verdict === "correct") {
        // A correct mark never goes to Label Studio, so don't repeat an old import error here.
        message.success("Marked correct");
        return;
      }

      // Send the reviewer to the Label Studio task made for this alarm's first incorrect detection.
      const tasks = Object.values(current.detection_verdicts ?? {}).filter(
        (v) => v.verdict === "incorrect" && v.ls_task_id,
      );
      const first = tasks[0];
      const base = labelStudio.catalog?.label_studio_url;
      const projectId = first?.label_studio_project_id ?? labelStudio.projectId;
      if (first && base && projectId) {
        const url = `${base}/projects/${projectId}/data?task=${first.ls_task_id}`;
        if (lsTab) lsTab.location.replace(url);
        else window.open(url, "_blank", "noopener");
        message.success(
          tasks.length > 1
            ? `Marked incorrect. Label Studio opened (task 1 of ${tasks.length}). Fix it there, then submit.`
            : "Marked incorrect. Label Studio opened. Fix it there, then submit.",
        );
      } else {
        lsTab?.close();
        const why = current.retrain?.label_studio_error ?? "no task was created";
        message.warning(`Marked incorrect, but Label Studio could not open: ${why}`);
      }
    } catch {
      lsTab?.close();
      message.error("Could not save the mark");
      load();
    } finally {
      setMarkingId(null);
    }
  };

  const confirmIncorrect = () => {
    if (!incorrectFor || !incorrectReason) return;
    const ev = incorrectFor;
    const reason = incorrectReason;
    setIncorrectFor(null);
    setIncorrectReason(null);
    void markEvent(ev, "incorrect", reason);
  };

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
          load();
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
  const selectedEventIds = selectedRowKeys.map(String);
  const bulkProgressPercent = bulkProgress?.total
    ? Math.round((bulkProgress.processed / bulkProgress.total) * 100)
    : 0;
  const equipmentConfDirty =
    Math.round(equipmentConfThreshold * 100) !== Math.round(savedEquipmentConfThreshold * 100);

  const replaceEvent = (updated: EventView) => {
    setData((rows) => rows.map((row) => (row.event_id === updated.event_id ? updated : row)));
  };

  const removeEventsFromTable = (ids: string[]) => {
    const idSet = new Set(ids);
    setData((rows) => rows.filter((row) => !idSet.has(row.event_id)));
    setTotal((value) => Math.max(0, value - idSet.size));
    setSelectedRowKeys((keys) => keys.filter((key) => !idSet.has(String(key))));
  };

  const runSelectedSparkDetection = async () => {
    if (!selectedEventIds.length) return;
    const ids = selectedEventIds;
    setBulkRunning("spark");
    setBulkProgress({
      kind: "spark",
      total: ids.length,
      processed: 0,
      ok: 0,
      failed: 0,
      currentId: null,
    });
    let ok = 0;
    let failed = 0;
    try {
      for (const id of ids) {
        setBulkProgress((prev) => (prev ? { ...prev, currentId: id } : prev));
        try {
          replaceEvent(await runEventSparkDetection(id));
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
      if (failed) {
        message.warning(`AI detection finished: ${ok} updated, ${failed} failed`);
      } else {
        message.success(`AI detection finished for ${ok} selected event(s)`);
      }
      setSelectedRowKeys([]);
    } finally {
      setBulkRunning(null);
      setBulkProgress(null);
    }
  };

  const runSelectedVlm = async () => {
    if (!selectedEventIds.length) return;
    const ids = selectedEventIds;
    setBulkRunning("vlm");
    setBulkProgress({
      kind: "vlm",
      total: ids.length,
      processed: 0,
      ok: 0,
      failed: 0,
      currentId: null,
    });
    let ok = 0;
    let failed = 0;
    try {
      for (const id of ids) {
        setBulkProgress((prev) => (prev ? { ...prev, currentId: id } : prev));
        try {
          replaceEvent(await runEventVlm(id));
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
      if (failed) {
        message.warning(`AI Validation (VLM) finished: ${ok} updated, ${failed} failed`);
      } else {
        message.success(`AI Validation (VLM) finished for ${ok} selected event(s)`);
      }
      setSelectedRowKeys([]);
    } finally {
      setBulkRunning(null);
      setBulkProgress(null);
    }
  };

  const runSelectedEquipmentDetection = async () => {
    if (!selectedEventIds.length) return;
    const ids = selectedEventIds;
    setBulkRunning("equipment");
    setBulkProgress({
      kind: "equipment",
      total: ids.length,
      processed: 0,
      ok: 0,
      failed: 0,
      currentId: null,
    });
    let ok = 0;
    let failed = 0;
    try {
      for (const id of ids) {
        setBulkProgress((prev) => (prev ? { ...prev, currentId: id } : prev));
        try {
          replaceEvent(await runEventEquipmentDetection(id, equipmentConfThreshold));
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
      const pct = Math.round(equipmentConfThreshold * 100);
      if (failed) {
        message.warning(`OHL detection @ ${pct}% finished: ${ok} updated, ${failed} failed`);
      } else {
        message.success(`OHL detection @ ${pct}% finished for ${ok} selected event(s)`);
      }
      setSelectedRowKeys([]);
    } finally {
      setBulkRunning(null);
    }
  };

  const deleteEvents = async (ids: string[], silent = false) => {
    if (!ids.length) return;
    setBulkRunning("delete");
    let ok = 0;
    let failed = 0;
    const deletedIds: string[] = [];
    try {
      for (const id of ids) {
        try {
          await deleteEvent(id);
          ok += 1;
          deletedIds.push(id);
        } catch {
          failed += 1;
        }
      }
      if (deletedIds.length) removeEventsFromTable(deletedIds);
      if (failed) {
        message.warning(`Deleted ${ok} event(s), ${failed} failed`);
      } else if (!silent) {
        message.success(`Deleted ${ok} event(s)`);
      }
      load();
    } finally {
      setBulkRunning(null);
    }
  };

  const UNDO_SECONDS = 7;

  /** Hide the alarms now, show an Undo toast, and only delete on the server once the toast runs out. */
  const scheduleDelete = (ids: string[]) => {
    if (!ids.length) return;
    const key = `delete-${Date.now()}-${ids[0]}`;
    setHiddenIds((prev) => new Set([...prev, ...ids]));
    setSelectedRowKeys((keys) => keys.filter((k) => !ids.includes(String(k))));

    const unhide = () =>
      setHiddenIds((prev) => {
        const next = new Set(prev);
        ids.forEach((id) => next.delete(id));
        return next;
      });

    const timer = window.setTimeout(async () => {
      pendingDeletes.current.delete(key);
      notification.destroy(key);
      await deleteEvents(ids, true);
      unhide();
    }, UNDO_SECONDS * 1000);
    pendingDeletes.current.set(key, { ids, timer });

    const gone = ids.length === 1 ? data.find((r) => r.event_id === ids[0]) : undefined;
    const title = ids.length === 1 ? `Alarm ${ids[0]} deleted` : `${ids.length} alarms deleted`;
    // Plain-language summary of what was removed, so it is clear what Undo brings back.
    const MARK_WORDS = { incorrect: "Marked incorrect", correct: "Marked correct" } as Record<string, string>;
    const detail = gone
      ? [
          MARK_WORDS[queueMarkFor(gone).mark] ?? "Not reviewed",
          gone.event_date ? dayjs(gone.event_date).format("D MMM YYYY") : "",
        ]
          .filter(Boolean)
          .join(" · ")
      : "Removed from the queue";

    notification.open({
      key,
      placement: "bottomRight",
      duration: UNDO_SECONDS,
      showProgress: false,
      pauseOnHover: false,
      closable: false,
      className: "queue-undo",
      style: {
        width: 340,
        padding: 0,
        borderRadius: 14,
        background: "transparent",
        border: "1px solid rgba(128, 128, 128, 0.22)",
        boxShadow: "0 12px 32px rgba(16, 24, 40, 0.14), 0 2px 6px rgba(16, 24, 40, 0.06)",
      },
      message: (
        <UndoToastBody
          title={title}
          detail={detail}
          seconds={UNDO_SECONDS}
          onUndo={() => {
            window.clearTimeout(timer);
            pendingDeletes.current.delete(key);
            unhide();
            notification.destroy(key);
          }}
        />
      ),
    });
  };

  // Leaving the page finishes any delete that is still waiting, so nothing is left half-deleted.
  useEffect(() => {
    const pending = pendingDeletes.current;
    return () => {
      pending.forEach(({ ids, timer }) => {
        window.clearTimeout(timer);
        ids.forEach((id) => void deleteEvent(id).catch(() => undefined));
      });
      pending.clear();
    };
  }, []);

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

  const patch = (p: Partial<EventQuery>) => {
    setPage(1);
    setFilters((f) => ({ ...f, ...p }));
  };

  /** One removable chip per active filter, shown under the filter boxes. */
  const filterChips: { key: string; label: string; onClose: () => void }[] = [];
  if (filters.search)
    filterChips.push({
      key: "search",
      label: `Event ID: ${filters.search}`,
      onClose: () => {
        setSearchText("");
        patch({ search: undefined });
      },
    });
  if (filters.status)
    filterChips.push({
      key: "status",
      label: `Review status: ${filters.status === "verified" ? "Verified" : "Unverified"}`,
      onClose: () => patch({ status: undefined }),
    });
  if (filters.completeness)
    filterChips.push({
      key: "completeness",
      label: `Video files: ${filters.completeness === "complete" ? "Complete" : "Incomplete"}`,
      onClose: () => patch({ completeness: undefined }),
    });
  if (filters.ohl)
    filterChips.push({
      key: "ohl",
      label: `OHL: ${({ not_analyzed: "Not run", detected: "Detected", none: "No OHL", error: "Error" } as Record<string, string>)[filters.ohl] ?? filters.ohl}`,
      onClose: () => patch({ ohl: undefined }),
    });
  if (filters.dateFrom || filters.dateTo)
    filterChips.push({
      key: "date",
      label: `Date: ${filters.dateFrom ?? "…"} → ${filters.dateTo ?? "…"}`,
      onClose: () => patch({ dateFrom: undefined, dateTo: undefined }),
    });
  for (const label of filters.prediction ?? [])
    filterChips.push({
      key: `ai-${label}`,
      label: `AI: ${label}`,
      onClose: () => {
        const next = (filters.prediction ?? []).filter((x) => x !== label);
        if (!next.length) setQueueView("all");
        patch({ prediction: next.length ? next : undefined });
      },
    });
  for (const label of filters.human_label ?? [])
    filterChips.push({
      key: `human-${label}`,
      label: `Human: ${label}`,
      onClose: () => {
        const next = (filters.human_label ?? []).filter((x) => x !== label);
        patch({ human_label: next.length ? next : undefined });
      },
    });
  if (filters.hasArc)
    filterChips.push({
      key: "arc",
      label: "Marked arc only",
      onClose: () => patch({ hasArc: undefined }),
    });
  const clearAllFilters = () => {
    setSearchText("");
    setQueueView("all");
    setPage(1);
    setFilters({});
  };

  const columns: ColumnsType<EventView> = [
    {
      title: "Event ID",
      dataIndex: "event_id",
      key: "event_id",
      sorter: true,
      align: "center",
      width: 100,
      render: (id: string) => (
        <Tooltip title="Open this alarm">
          <Typography.Link
            strong
            style={{ color: "rgba(0, 0, 0, 0.88)" }}
            onClick={(e) => {
              e.stopPropagation();
              navigate(`/verify/${id}`);
            }}
          >
            {id}
          </Typography.Link>
        </Tooltip>
      ),
    },
    {
      title: "Date",
      dataIndex: "event_date",
      key: "event_date",
      sorter: true,
      align: "center",
      width: 115,
      render: (d: string | null) => d ?? <Typography.Text type="secondary">—</Typography.Text>,
    },
    {
      title: "Status",
      dataIndex: "verification_status",
      key: "verification_status",
      align: "center",
      width: 120,
      render: (_, r) => {
        const m = queueMarkFor(r);
        const b = MARK_TAG[m.mark];
        const detail = m.total ? ` (${m.correct} correct, ${m.incorrect} incorrect of ${m.total})` : "";
        return (
          <Tooltip title={`${b.text}${detail}`}>
            <Tag color={b.color} style={{ marginInlineEnd: 0 }}>{b.text}</Tag>
          </Tooltip>
        );
      },
    },
    {
      title: "Confidence",
      key: "confidence",
      align: "center",
      width: 140,
      sorter: true,
      render: (_, r) => {
        const spark = sparkDetectionFor(r);
        if (spark.status === "not_analyzed") {
          return <Typography.Text type="secondary">—</Typography.Text>;
        }
        const conf =
          spark.summary.peak_tier_conf != null
            ? spark.summary.peak_tier_conf
            : spark.summary.max_spark_conf;
        if (!spark.summary.detected && spark.status === "analyzed") {
          return <Typography.Text type="secondary">—</Typography.Text>;
        }
        const pct = Math.round(conf * 100);
        return (
          <Progress
            percent={pct}
            size="small"
            strokeColor={pct >= 70 ? "#52c41a" : pct >= 50 ? "#faad14" : "#ff4d4f"}
            format={(v) => `${v}%`}
            style={{ minWidth: 110, margin: 0 }}
          />
        );
      },
    },
    {
      title: "AI label",
      key: "ai_label",
      align: "center",
      width: 150,
      render: (_, r) => {
        const spark = sparkDetectionFor(r);
        const label = formatQueueAiLabel(r);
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
      align: "center",
      width: 120,
      render: (_, r) => renderOhlStatus(r),
    },
    {
      title: "Notes",
      key: "comments",
      width: 64,
      align: "center",
      render: (_, r) =>
        r.comments.length > 0 ? (
          <Tooltip title="Open comments">
            <Button
              type="text"
              aria-label={`Open ${r.comments.length} comment(s) on alarm ${r.event_id}`}
              onClick={(e) => {
                e.stopPropagation();
                navigate(`/verify/${r.event_id}?focus=comments`);
              }}
            >
              <Badge count={r.comments.length} size="small">
                <CommentOutlined style={{ fontSize: 16 }} />
              </Badge>
            </Button>
          </Tooltip>
        ) : (
          <Typography.Text type="secondary">—</Typography.Text>
        ),
    },
    {
      title: "Actions",
      key: "actions",
      width: 64,
      align: "center",
      fixed: "right",
      render: (_, r) => (
        <span onClick={(event) => event.stopPropagation()}>
          <Dropdown
            trigger={["click"]}
            menu={{
              style: { minWidth: 200 },
              items: [
                // Offer only the mark that would change something: a Correct alarm can only be marked incorrect, and vice versa.
                ...(queueMarkFor(r).mark !== "correct"
                  ? [{ key: "correct", label: "Mark correct", icon: <CheckOutlined />, disabled: markingId !== null }]
                  : []),
                ...(queueMarkFor(r).mark !== "incorrect"
                  ? [{ key: "incorrect", label: "Mark incorrect", icon: <CloseOutlined />, danger: true, disabled: markingId !== null }]
                  : []),
                { type: "divider" },
                { key: "review", label: "Review detection", icon: <EyeOutlined /> },
                { key: "delete", label: "Delete from queue", danger: true, icon: <DeleteOutlined /> },
              ],
              onClick: ({ key, domEvent }) => {
                domEvent.stopPropagation();
                if (key === "correct") void markEvent(r, "correct");
                if (key === "incorrect") setIncorrectFor(r);
                if (key === "review") navigate(`/verify/${r.event_id}`);
                if (key === "delete") scheduleDelete([r.event_id]);
              },
            }}
          >
            <Button
              type="text"
              icon={<EllipsisOutlined style={{ fontSize: 20 }} />}
              loading={markingId === r.event_id}
              aria-label="Actions"
            />
          </Dropdown>
        </span>
      ),
    },
  ];

  const onTableChange = (
    pagination: TablePaginationConfig,
    _f: unknown,
    sorter: any,
  ) => {
    setPage(pagination.current ?? 1);
    setPageSize(pagination.pageSize ?? 20);
    if (sorter?.field) {
      setSort({ field: sorter.field, order: sorter.order ?? "descend" });
    }
  };

  return (
    <PageContainer
      header={{
        title: "Alarm Queue",
        breadcrumb: { items: [{ title: "OACS" }, { title: "Alarm Queue" }] },
      }}
      content="Watch both clips, then mark each alarm Correct or Incorrect. A flash away from the pantograph–wire contact point is a false alarm."
      extra={[
        <Space key="queue-actions" size={8} align="center" style={{ whiteSpace: "nowrap" }}>
          <LabelStudioProjectSelect
            inline
            size="middle"
            showOpenLink={false}
            value={labelStudio.projectId}
            onChange={labelStudio.setProjectId}
          />
          <Popover
            trigger="click"
            placement="bottomRight"
            title={
              <Space style={{ width: "100%", justifyContent: "space-between" }}>
                <span>Admin tools</span>
                <Tag color={selectedRowKeys.length ? "blue" : "default"} style={{ marginInlineEnd: 0 }}>
                  {selectedRowKeys.length} selected
                </Tag>
              </Space>
            }
            styles={{ body: { padding: 20 } }}
            content={
              <div style={{ width: 340 }}>
                <Typography.Text type="secondary" style={{ fontSize: 12, display: "block", marginBottom: 12 }}>
                  Bulk actions run on the rows you tick in the table.
                </Typography.Text>

                <Space direction="vertical" size={8} style={{ width: "100%" }}>
                  <Tooltip title="Run spark dual-head detection (primary alarm AI)">
                    <Button
                      block
                      size="large"
                      style={{ textAlign: "left", display: "flex", alignItems: "center" }}
                      icon={<ThunderboltFilled />}
                      disabled={!selectedRowKeys.length || !!bulkRunning}
                      loading={bulkRunning === "spark"}
                      onClick={runSelectedSparkDetection}
                    >
                      Run AI detection
                    </Button>
                  </Tooltip>
                  <Tooltip title="Optional MiniCPM validator — does not set queue tier">
                    <Button
                      block
                      size="large"
                      style={{ textAlign: "left", display: "flex", alignItems: "center" }}
                      icon={<ExperimentOutlined />}
                      disabled={!selectedRowKeys.length || !!bulkRunning || vlmRunning}
                      loading={bulkRunning === "vlm"}
                      onClick={runSelectedVlm}
                    >
                      AI Validation (VLM)
                    </Button>
                  </Tooltip>
                </Space>

                <Divider style={{ margin: "16px 0" }} />

                <Typography.Text strong style={{ display: "block", marginBottom: 2 }}>
                  OHL confidence threshold
                </Typography.Text>
                <Typography.Text type="secondary" style={{ fontSize: 12, display: "block", marginBottom: 8 }}>
                  Equipment detections below this confidence are ignored.
                </Typography.Text>
                <Space.Compact style={{ width: "100%" }}>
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
                    style={{ flex: 1 }}
                  />
                  <Button
                    type="primary"
                    disabled={!equipmentConfDirty || !!bulkRunning}
                    onClick={saveEquipmentConfidence}
                  >
                    Save
                  </Button>
                </Space.Compact>

                <Divider style={{ margin: "16px 0" }} />

                <Popconfirm
                  title="Delete selected events?"
                  description={`Remove ${selectedRowKeys.length} selected event(s) and their saved labels/detections.`}
                  okText="Delete"
                  okButtonProps={{ danger: true }}
                  disabled={!selectedRowKeys.length || !!bulkRunning}
                  onConfirm={() => scheduleDelete(selectedEventIds)}
                >
                  <Button
                    block
                    danger
                    icon={<DeleteOutlined />}
                    disabled={!selectedRowKeys.length || !!bulkRunning}
                    loading={bulkRunning === "delete"}
                  >
                    Delete selected
                  </Button>
                </Popconfirm>
              </div>
            }
          >
            <Badge count={selectedRowKeys.length} size="small" offset={[-4, 4]}>
              <Button icon={<SettingOutlined />}>Admin tools</Button>
            </Badge>
          </Popover>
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
      <Modal
        open={!!incorrectFor}
        title={
          incorrectFor ? (
            <div>
              <div style={{ fontSize: 18, fontWeight: 600 }}>Mark alarm {incorrectFor.event_id} incorrect</div>
              <div style={{ fontSize: 13, fontWeight: 400, color: "rgba(0,0,0,0.55)", marginTop: 4 }}>
                What needs fixing? Label Studio opens in a new tab with this clip.
              </div>
            </div>
          ) : (
            ""
          )
        }
        okText="Mark incorrect"
        okButtonProps={{ danger: true, disabled: !incorrectReason, icon: <ExportOutlined /> }}
        cancelText="Cancel"
        onOk={confirmIncorrect}
        onCancel={() => {
          setIncorrectFor(null);
          setIncorrectReason(null);
        }}
        destroyOnHidden
        width={540}
        styles={{ body: { paddingTop: 8 } }}
      >
        <div role="radiogroup" aria-label="What needs fixing" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {INCORRECT_OPTIONS.map((o) => {
            const on = incorrectReason === o.value;
            return (
              <button
                key={o.value}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => setIncorrectReason(o.value)}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 14,
                  width: "100%",
                  textAlign: "left",
                  padding: "14px 16px",
                  borderRadius: 12,
                  cursor: "pointer",
                  background: on ? o.tint : "#fff",
                  border: `1.5px solid ${on ? o.accent : "#e5e5e5"}`,
                  boxShadow: on ? `0 0 0 3px ${o.accent}22` : "none",
                  transition: "border-color 0.15s, background 0.15s, box-shadow 0.15s",
                  font: "inherit",
                }}
              >
                <span
                  style={{
                    width: 38,
                    height: 38,
                    borderRadius: 10,
                    flexShrink: 0,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontSize: 17,
                    background: on ? o.accent : o.tint,
                    color: on ? "#fff" : o.accent,
                    transition: "background 0.15s, color 0.15s",
                  }}
                >
                  {o.icon}
                </span>
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: "block", fontWeight: 600, color: "rgba(0,0,0,0.88)" }}>{o.title}</span>
                  <span style={{ display: "block", fontSize: 13, color: "rgba(0,0,0,0.55)", marginTop: 2 }}>{o.hint}</span>
                </span>
                <span
                  aria-hidden
                  style={{
                    width: 20,
                    height: 20,
                    borderRadius: "50%",
                    flexShrink: 0,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    border: `1.5px solid ${on ? o.accent : "#d0d0d0"}`,
                    background: on ? o.accent : "#fff",
                    color: "#fff",
                    fontSize: 11,
                  }}
                >
                  {on ? <CheckOutlined /> : null}
                </span>
              </button>
            );
          })}
        </div>
      </Modal>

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
                {bulkProgress.processed}/{bulkProgress.total} events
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
              {vlm.modelState === "ready" && (
                <Tag color="success">AI engine ready</Tag>
              )}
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

      <Card size="small" style={{ marginBottom: 28 }} styles={{ body: { padding: "20px 24px 28px" } }}>
        <Row gutter={[16, 16]} align="bottom">
          <Col xs={24} md={8} lg={4}>
            <FilterField label="View">
              <Select
                style={{ width: "100%" }}
                value={queueView}
                options={[
                  { label: "All events", value: "all" },
                  { label: "Non-alerts", value: "non-alerts" },
                ]}
                onChange={(value: "all" | "non-alerts") => {
                  setQueueView(value);
                  patch({
                    prediction: value === "non-alerts" ? [...NON_ALERT_AI_LABELS] : undefined,
                  });
                }}
              />
            </FilterField>
          </Col>
          <Col xs={24} md={8} lg={5}>
            <FilterField label="Event ID">
              <Input.Search
                allowClear
                placeholder="Search event ID"
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                onSearch={(v) => patch({ search: v || undefined })}
              />
            </FilterField>
          </Col>
          <Col xs={12} md={8} lg={4}>
            <FilterField label="Review status">
              <Select
                allowClear
                style={{ width: "100%" }}
                placeholder="All"
                value={filters.status}
                options={[
                  { label: "Verified", value: "verified" },
                  { label: "Unverified", value: "unverified" },
                ]}
                onChange={(v) => patch({ status: v })}
              />
            </FilterField>
          </Col>
          <Col xs={12} md={8} lg={5}>
            <FilterField label="Video files">
              <Select
                allowClear
                style={{ width: "100%" }}
                placeholder="All"
                value={filters.completeness}
                options={[
                  { label: "Complete", value: "complete" },
                  { label: "Incomplete", value: "incomplete" },
                ]}
                onChange={(v) => patch({ completeness: v })}
              />
            </FilterField>
          </Col>
          <Col xs={12} md={8} lg={6}>
            <FilterField label="OHL equipment detection">
              <Select
                allowClear
                style={{ width: "100%" }}
                placeholder="All"
                value={filters.ohl}
                options={[
                  { label: "Not run", value: "not_analyzed" },
                  { label: "Detected", value: "detected" },
                  { label: "No OHL", value: "none" },
                  { label: "Error", value: "error" },
                ]}
                onChange={(v) => patch({ ohl: v })}
              />
            </FilterField>
          </Col>
          <Col xs={24} md={8} lg={6}>
            <FilterField label="Alarm date">
              <RangePicker
                style={{ width: "100%" }}
                value={
                  filters.dateFrom || filters.dateTo
                    ? [
                        filters.dateFrom ? dayjs(filters.dateFrom) : null,
                        filters.dateTo ? dayjs(filters.dateTo) : null,
                      ]
                    : null
                }
                onChange={(vals) =>
                  patch({
                    dateFrom: vals?.[0] ? dayjs(vals[0]).format("YYYY-MM-DD") : undefined,
                    dateTo: vals?.[1] ? dayjs(vals[1]).format("YYYY-MM-DD") : undefined,
                  })
                }
              />
            </FilterField>
          </Col>
          <Col xs={24} md={12} lg={6}>
            <FilterField label="AI label (spark)">
              <Select
                mode="multiple"
                allowClear
                style={{ width: "100%" }}
                placeholder="All"
                value={filters.prediction ?? []}
                options={MODEL_LABELS.map((c) => ({ label: c, value: c }))}
                onChange={(v) => patch({ prediction: v.length ? v : undefined })}
                maxTagCount={0}
                maxTagPlaceholder={(omitted) => `${omitted.length} selected`}
              />
            </FilterField>
          </Col>
          <Col xs={24} md={12} lg={6}>
            <FilterField label="Human label">
              <Select
                mode="multiple"
                allowClear
                style={{ width: "100%" }}
                placeholder="All"
                value={filters.human_label ?? []}
                options={HUMAN_LABELS.map((c) => ({ label: c, value: c }))}
                onChange={(v) => patch({ human_label: v.length ? v : undefined })}
                maxTagCount={0}
                maxTagPlaceholder={(omitted) => `${omitted.length} selected`}
              />
            </FilterField>
          </Col>
          <Col xs={24} md={24} lg={6} style={{ display: "flex", justifyContent: "flex-end" }}>
            <div style={{ display: "flex", alignItems: "center", height: 32, transform: "translateY(-3px)" }}>
              <Tooltip title="Only alarms with the arc already marked in the video.">
                <div>
                  <CaptionedControl caption="Marked arc">
                    <Switch
                      checked={!!filters.hasArc}
                      onChange={(v) => patch({ hasArc: v || undefined })}
                      aria-label="Marked arc only"
                    />
                  </CaptionedControl>
                </div>
              </Tooltip>
              <Divider type="vertical" style={{ height: 40, margin: 0 }} />
              <CaptionedControl caption="Refresh">
                <Button
                  type="text"
                  shape="circle"
                  onClick={() => void refresh()}
                  disabled={refreshing}
                  aria-label="Refresh"
                  icon={<ReloadOutlined spin={refreshing} style={{ fontSize: 20, color: "rgba(0,0,0,0.45)" }} />}
                  style={{
                    width: 30,
                    minWidth: 30,
                    height: 30,
                    padding: 0,
                    background: "transparent",
                    border: "none",
                    boxShadow: "none",
                    display: "inline-flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}
                />
              </CaptionedControl>
            </div>
          </Col>
        </Row>
        {filterChips.length > 0 && (
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              gap: 8,
              marginTop: 24,
              paddingTop: 16,
              borderTop: "1px solid rgba(0,0,0,0.06)",
            }}
          >
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              Active filters
            </Typography.Text>
            {filterChips.map((c) => (
              <Tag key={c.key} closable color="blue" onClose={(e) => { e.preventDefault(); c.onClose(); }} style={{ marginInlineEnd: 0 }}>
                {c.label}
              </Tag>
            ))}
            <Button type="link" size="small" onClick={clearAllFilters}>
              Clear all
            </Button>
          </div>
        )}
      </Card>

      <Card size="small" style={{ marginBottom: 28 }} styles={{ body: { padding: 0, position: "relative" } }}>
        <style>{`
          @keyframes queue-bar { 0% { left: -40%; } 100% { left: 100%; } }
          @keyframes queue-undo-bar { from { transform: scaleX(1); } to { transform: scaleX(0); } }
          .queue-undo .ant-notification-notice-message { margin: 0 !important; padding: 0 !important; }
          .queue-undo.ant-notification-notice { padding: 0 !important; }
          /* Centre sortable headings exactly over their centred cells; the sort arrows sit at the right edge. */
          .queue-table th.ant-table-column-has-sorters { position: relative; }
          .queue-table th.ant-table-column-has-sorters .ant-table-column-sorters { justify-content: center; }
          .queue-table th.ant-table-column-has-sorters .ant-table-column-title { flex: none; }
          .queue-table th.ant-table-column-has-sorters .ant-table-column-sorter { position: absolute; right: 10px; top: 50%; transform: translateY(-50%); margin: 0; }
        `}</style>
        <div
          aria-hidden
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            right: 0,
            height: 3,
            overflow: "hidden",
            borderRadius: "8px 8px 0 0",
            opacity: loading || refreshing ? 1 : 0,
            transition: "opacity 0.25s",
            zIndex: 5,
          }}
        >
          <div
            style={{
              position: "absolute",
              top: 0,
              width: "40%",
              height: "100%",
              background: "linear-gradient(90deg, transparent, #1677ff, transparent)",
              animation: "queue-bar 1s ease-in-out infinite",
            }}
          />
        </div>
        <div
          style={{
            padding: "24px 28px 12px",
            opacity: loading || refreshing ? 0.55 : 1,
            transition: "opacity 0.25s",
            pointerEvents: loading || refreshing ? "none" : undefined,
          }}
        >
        <Table<EventView>
          className="queue-table"
          rowKey="event_id"
          rowSelection={{
            selectedRowKeys,
            preserveSelectedRowKeys: true,
            onChange: setSelectedRowKeys,
          }}
          columns={columns}
          dataSource={data.filter((r) => !hiddenIds.has(r.event_id))}
          loading={false}
          size="middle"
          scroll={{ x: 960 }}
          expandable={{
            expandedRowRender: (r) => <QueueVideos event={r} />,
            expandIcon: ({ expanded, onExpand, record }) => (
              <Button
                type="text"
                size="small"
                aria-label={expanded ? "Hide videos" : "Show videos"}
                icon={expanded ? <DownOutlined /> : <RightOutlined />}
                onClick={(e) => onExpand(record, e)}
              />
            ),
            rowExpandable: () => true,
          }}
          onChange={onTableChange}
          pagination={{
            current: page,
            pageSize,
            total: Math.max(0, total - hiddenIds.size),
            showSizeChanger: true,
            showTotal: (t, range) => `${range[0]}–${range[1]} of ${t.toLocaleString()} events`,
            style: { margin: "24px 4px 12px" },
            pageSizeOptions: [10, 20, 50, 100],
          }}
        />
        </div>
      </Card>
    </PageContainer>
  );
}
