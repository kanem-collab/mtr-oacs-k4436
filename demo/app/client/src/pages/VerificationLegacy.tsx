/**
 * Verification page (plan §13): v5 zones wired to real event data.
 * Data: fetchEvent → spark_detection + equipment_detection for gantt/gallery;
 * human arc_segments + saveSegments; submitVerdict + Label Studio; runEventSparkDetection / VLM / OHL.
 */
import {
  ArrowLeftOutlined,
  CheckOutlined,
  CloseOutlined,
  DeleteOutlined,
  DownloadOutlined,
  ExperimentOutlined,
  InfoCircleOutlined,
  LinkOutlined,
  PauseCircleFilled,
  PlayCircleFilled,
  RetweetOutlined,
  SaveOutlined,
  StepBackwardOutlined,
  StepForwardOutlined,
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
  Descriptions,
  Divider,
  Empty,
  Image,
  Input,
  InputNumber,
  List,
  Modal,
  Radio,
  Row,
  Segmented,
  Space,
  Spin,
  Statistic,
  Tag,
  Tooltip,
  Typography,
} from "antd";
import { LabelStudioProjectSelect } from "../components/LabelStudioProjectSelect";
import { useLabelStudioProjects } from "../hooks/useLabelStudioProjects";
import { useCallbackRef } from "./useCallbackRef";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  addComment,
  fetchEvent,
  fetchEvents,
  fetchNextUnverified,
  mediaUrl,
  runEventEquipmentDetection,
  runEventSparkDetection,
  runEventVlm,
  saveLabel,
  type SparkDetectionBox,
  type SparkDetectionSegment,
  incorrectVerdictSuccessMessage,
  submitVerdict,
  saveSegments,
  type ArcSegment,
  type EquipmentAnnotatedFrame,
  type EquipmentDetectionBox,
  type EquipmentDetectionSegment,
  type EventView,
  equipmentDetectionsExportUrl,
} from "../api";
import {
  HUMAN_LABELS,
  SPARK_TIER_LABELS,
  contextColor,
  contextSectionDescription,
  contextSectionTitle,
  contextOpmsFolder,
  fmtMs,
  humanLabelColor,
  modelArcText,
  modelLabelColor,
  formatQueueAiLabel,
  sparkDetectionFor,
  sparkTierColor,
} from "../constants";
import { useReviewer, useThemeMode } from "../main";
import {
  clampEquipmentConfThreshold,
  getSavedEquipmentConfThreshold,
} from "../settings";

function brightnessEnvelope(seed: string): number[] {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  const out: number[] = [];
  let x = (h >>> 0) / 0xffffffff;
  for (let i = 0; i < 64; i++) {
    x = (x * 9301 + 49297) % 233280 / 233280;
    const base = 0.25 + 0.2 * Math.sin(i / 5);
    out.push(Math.max(0.05, Math.min(1, base + x * 0.35)));
  }
  return out;
}

type Side = "left" | "right";

const SIDES: Side[] = ["left", "right"];
const ZERO_SIDE_TIMES: Record<Side, number> = { left: 0, right: 0 };
const ZERO_SIDE_PLAYING: Record<Side, boolean> = { left: false, right: false };
const EMPTY_IN_MARKS: Record<Side, number | null> = { left: null, right: null };
const LABEL_COL = 168;
const COL_GAP = 8;
const HUMAN_ARC_ROW = "Human arc";

type LaneFilter = "both" | Side;
type GanttKind = "ai-spark" | "ai-equipment" | "human" | "suggested";

interface GanttBar {
  id: string;
  kind: GanttKind;
  rowLabel: string;
  side: Side;
  start_ms: number;
  end_ms: number;
  tier?: string | null;
  tierConf?: number | null;
  sparkConf?: number | null;
  peakTs?: number | null;
  segmentId?: string;
  className?: string;
  frames?: SparkDetectionBox[];
}

const EQUIPMENT_ROW_COLOR: Record<string, string> = {
  "section insulator": "#9C27B0",
  "neutral section": "#2196F3",
  overlap: "#3F51B5",
};

const SPARK_ROW_COLOR: Record<string, string> = {
  "Normal spark": "#FFC107",
  Spark: "#FF9800",
  "Excessive spark": "#F44336",
};

function tierForSparkSegment(side: Side, seg: SparkDetectionSegment, boxes: SparkDetectionBox[]): string {
  const inRange = boxes.filter(
    (b) => b.side === side && b.timestamp_ms >= seg.start_ms && b.timestamp_ms <= seg.end_ms,
  );
  if (!inRange.length) return "Spark";
  const best = [...inRange].sort((a, b) => b.tier_conf - a.tier_conf || b.spark_conf - a.spark_conf)[0];
  return best.tier || "Spark";
}

export function Verification() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { message } = App.useApp();
  const { dark } = useThemeMode();
  const { reviewer } = useReviewer();
  const labelStudio = useLabelStudioProjects();

  const [event, setEvent] = useState<EventView | null>(null);
  const [loading, setLoading] = useState(true);
  const [segments, setSegments] = useState<ArcSegment[]>([]);
  const [humanLabel, setHumanLabel] = useState<string | null>(null);
  const [activeSegId, setActiveSegId] = useState<string | null>(null);
  const [activeSide, setActiveSide] = useState<Side>("left");
  const [sideTimes, setSideTimes] = useState<Record<Side, number>>({ ...ZERO_SIDE_TIMES });
  const [playingSides, setPlayingSides] = useState<Record<Side, boolean>>({
    ...ZERO_SIDE_PLAYING,
  });
  const [loop, setLoop] = useState(false);
  const [saving, setSaving] = useState(false);
  const [advancing, setAdvancing] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [detectingEquipment, setDetectingEquipment] = useState(false);
  const [equipmentConfThreshold, setEquipmentConfThreshold] = useState(
    getSavedEquipmentConfThreshold,
  );
  const [commentText, setCommentText] = useState("");
  const [leftDurationMs, setLeftDurationMs] = useState(0);
  const [rightDurationMs, setRightDurationMs] = useState(0);
  const [mediaStartOffsets, setMediaStartOffsets] = useState<Record<Side, number>>({
    left: 0,
    right: 0,
  });
  const [playableEndMs, setPlayableEndMs] = useState<Record<Side, number>>({
    left: 0,
    right: 0,
  });
  const [inMarks, setInMarks] = useState<Record<Side, number | null>>({ ...EMPTY_IN_MARKS });
  const [mediaErrors, setMediaErrors] = useState<Record<Side, string | null>>({
    left: null,
    right: null,
  });
  const [dirty, setDirty] = useState(false);
  const [laneView, setLaneView] = useState<LaneFilter>("both");
  const [timelineSel, setTimelineSel] = useState<{ side: Side; start_ms: number; end_ms: number } | null>(
    null,
  );
  const [selectedBarId, setSelectedBarId] = useState<string | null>(null);
  const [inspFrameIdx, setInspFrameIdx] = useState(0);
  const [frameZoomOpen, setFrameZoomOpen] = useState(false);
  const [detectingSpark, setDetectingSpark] = useState(false);
  const [vlmModalOpen, setVlmModalOpen] = useState(false);
  const [clipInfoOpen, setClipInfoOpen] = useState(false);
  const [dismissedSuggested, setDismissedSuggested] = useState(false);

  const leftRef = useRef<HTMLVideoElement>(null);
  const rightRef = useRef<HTMLVideoElement>(null);
  const rafRef = useRef<number>(0);
  const activeSideRef = useRef<Side>("left");
  const sideTimesRef = useRef<Record<Side, number>>({ ...ZERO_SIDE_TIMES });
  const playingSidesRef = useRef<Record<Side, boolean>>({ ...ZERO_SIDE_PLAYING });
  const leftDur = useRef(0);
  const rightDur = useRef(0);
  const mediaInitRef = useRef<Record<Side, boolean>>({ left: false, right: false });
  const mediaStartOffsetRef = useRef<Record<Side, number>>({ left: 0, right: 0 });
  const playableEndRef = useRef<Record<Side, number>>({ left: 0, right: 0 });
  const playBothInFlightRef = useRef(false);
  const railRefs = useRef<Record<Side, HTMLDivElement | null>>({ left: null, right: null });
  const videoWrapRefs = useRef<Record<Side, HTMLDivElement | null>>({ left: null, right: null });
  const suppressBarClickRef = useRef<string | null>(null);

  const leftPlayable = !!event && event.assets.left_mp4.exists && !event.assets.left_mp4.is_zero_byte;
  const rightPlayable = !!event && event.assets.right_mp4.exists && !event.assets.right_mp4.is_zero_byte;

  const activeMs = sideTimes[activeSide];
  const activeInMark = inMarks[activeSide];
  const playing = playingSides.left || playingSides.right;

  const sideMediaOffset = (side: Side) => mediaStartOffsetRef.current[side];

  const sideDurMs = (side: Side) =>
    side === "left" ? leftDur.current : rightDur.current;

  const sidePlayableEndMs = (side: Side) => {
    const cached = playableEndRef.current[side];
    if (cached > 0) return cached;
    const el = videoForSide(side);
    if (el && el.seekable.length > 0) {
      return el.seekable.end(el.seekable.length - 1) * 1000;
    }
    return sideDurMs(side);
  };

  const sideTimelineDurMs = (side: Side) => {
    const offset = sideMediaOffset(side);
    return Math.max(0, sidePlayableEndMs(side) - offset);
  };

  const refreshPlayableExtents = (side: Side) => {
    const el = videoForSide(side);
    if (!el || !Number.isFinite(el.duration) || el.duration <= 0) return;
    let endMs = el.duration * 1000;
    if (el.seekable.length > 0) {
      endMs = el.seekable.end(el.seekable.length - 1) * 1000;
    }
    const prev = playableEndRef.current[side];
    if (Math.abs(prev - endMs) < 1) return;
    playableEndRef.current[side] = endMs;
    setPlayableEndMs((s) => (Math.abs(s[side] - endMs) < 1 ? s : { ...s, [side]: endMs }));
  };

  const videoMsFromTimeline = (side: Side, timelineMs: number) =>
    timelineMs + sideMediaOffset(side);

  const timelineMsFromVideo = (side: Side, videoMs: number) =>
    Math.max(0, videoMs - sideMediaOffset(side));

  const sideDurationState = (side: Side) =>
    side === "left" ? leftDurationMs : rightDurationMs;

  const timelineDurationMs = (side: Side) =>
    Math.max(1, sideTimelineDurMs(side) || sideDurMs(side) - sideMediaOffset(side) || 5000);

  const videoForSide = (side: Side) =>
    side === "left" ? leftRef.current : rightRef.current;

  const isSidePlayable = (side: Side) =>
    side === "left" ? leftPlayable : rightPlayable;

  const selectSide = (side: Side) => {
    activeSideRef.current = side;
    setActiveSide(side);
  };

  const setSideTime = (side: Side, timelineMs: number) => {
    const timelineDur = sideTimelineDurMs(side);
    const clamped = Math.max(0, Math.min(timelineDur || timelineMs || 0, timelineMs));
    sideTimesRef.current = { ...sideTimesRef.current, [side]: clamped };
    setSideTimes((prev) =>
      Math.abs(prev[side] - clamped) < 0.5 ? prev : { ...prev, [side]: clamped },
    );
  };

  const setSidePlaying = (side: Side, next: boolean) => {
    playingSidesRef.current = { ...playingSidesRef.current, [side]: next };
    setPlayingSides((prev) => (prev[side] === next ? prev : { ...prev, [side]: next }));
  };

  const resetPlaybackRates = () => {
    if (leftRef.current) leftRef.current.playbackRate = 1;
    if (rightRef.current) rightRef.current.playbackRate = 1;
  };

  const sideAtEnd = (side: Side): boolean => {
    const el = videoForSide(side);
    const timelineDur = sideTimelineDurMs(side);
    if (!el || timelineDur <= 0) return false;
    const videoMs = el.currentTime * 1000;
    const timelineMs = Math.max(timelineMsFromVideo(side, videoMs), sideTimesRef.current[side]);
    return el.ended || sideVideoAtEnd(side, videoMs) || timelineMs >= timelineDur - 40;
  };

  const sideVideoAtEnd = (side: Side, videoMs: number) => {
    const endMs = sidePlayableEndMs(side);
    return videoMs >= endMs - 50;
  };

  const initMediaTimeline = (side: Side) => {
    const el = videoForSide(side);
    if (!el || mediaInitRef.current[side]) return;
    if (playingSidesRef.current.left || playingSidesRef.current.right) return;
    mediaInitRef.current[side] = true;

    void new Promise<number>((resolve) => {
      el.pause();
      el.playbackRate = 1;
      let settled = false;
      const finish = () => {
        if (settled) return;
        settled = true;
        el.removeEventListener("seeked", onSeeked);
        const seekableStartMs =
          el.seekable.length > 0 ? el.seekable.start(0) * 1000 : 0;
        const currentMs = el.currentTime * 1000;
        resolve(Math.max(seekableStartMs, currentMs));
      };
      const onSeeked = () => {
        requestAnimationFrame(() => requestAnimationFrame(finish));
      };
      el.addEventListener("seeked", onSeeked);
      try {
        el.currentTime = 0;
      } catch {
        finish();
      }
    }).then((offsetMs) => {
      mediaStartOffsetRef.current[side] = offsetMs;
      setMediaStartOffsets((prev) => ({ ...prev, [side]: offsetMs }));
      try {
        el.currentTime = offsetMs / 1000;
      } catch {}
      refreshPlayableExtents(side);
      setSideTime(side, 0);
      setSidePlaying(side, false);
    });
  };

  // ---- load event ----
  const loadEvent = useCallback(
    (eventId: string) => {
      setLoading(true);
      fetchEvent(eventId)
        .then((ev) => {
          setEvent(ev);
          setSegments(ev.arc_segments.map((s) => ({ ...s })));
          setHumanLabel(ev.human_label);
          setEquipmentConfThreshold(getSavedEquipmentConfThreshold());
          setActiveSegId(null);
          activeSideRef.current = "left";
          setActiveSide("left");
          sideTimesRef.current = { ...ZERO_SIDE_TIMES };
          playingSidesRef.current = { ...ZERO_SIDE_PLAYING };
          setSideTimes({ ...ZERO_SIDE_TIMES });
          setPlayingSides({ ...ZERO_SIDE_PLAYING });
          setInMarks({ ...EMPTY_IN_MARKS });
          setMediaErrors({ left: null, right: null });
          setDirty(false);
          leftDur.current = 0;
          rightDur.current = 0;
          setLeftDurationMs(0);
          setRightDurationMs(0);
          setMediaStartOffsets({ left: 0, right: 0 });
          setPlayableEndMs({ left: 0, right: 0 });
          mediaStartOffsetRef.current = { left: 0, right: 0 };
          playableEndRef.current = { left: 0, right: 0 };
          mediaInitRef.current = { left: false, right: false };
          setDismissedSuggested(false);
          setSelectedBarId(null);
          setTimelineSel(null);
        })
        .catch(() => message.error("Failed to load event"))
        .finally(() => setLoading(false));
    },
    [message],
  );

  useEffect(() => {
    if (id) {
      loadEvent(id);
    } else {
      // no id: jump to first unverified complete event
      fetchEvents({ status: "unverified", completeness: "complete", pageSize: 1 }).then((res) => {
        if (res.items[0]) navigate(`/verify/${res.items[0].event_id}`, { replace: true });
        else setLoading(false);
      });
    }
  }, [id, loadEvent, navigate]);

  useEffect(() => {
    if (event?.event_id) setEquipmentConfThreshold(getSavedEquipmentConfThreshold());
  }, [event?.event_id]);

  const brightness = useMemo(
    () => (event ? brightnessEnvelope(event.event_id) : []),
    [event],
  );

  // ---- playback loop ----
  const seekSideTo = useCallbackRef((side: Side, timelineMs: number): Promise<number> => {
    const el = videoForSide(side);
    const dur = sideDurMs(side);
    const offset = sideMediaOffset(side);
    const playableEnd = sidePlayableEndMs(side);
    const timelineDur = Math.max(0, playableEnd - offset);
    const clampedTimeline = Math.max(0, Math.min(timelineDur || timelineMs || 0, timelineMs));
    if (!el || !isSidePlayable(side) || dur <= 0) {
      setSideTime(side, clampedTimeline);
      return Promise.resolve(clampedTimeline);
    }

    const targetSec = Math.min(
      videoMsFromTimeline(side, clampedTimeline) / 1000,
      Math.max(offset / 1000, playableEnd / 1000 - 0.001),
    );
    setSideTime(side, clampedTimeline);

    if (Math.abs(el.currentTime - targetSec) < 0.02) {
      return Promise.resolve(timelineMsFromVideo(side, el.currentTime * 1000));
    }

    return new Promise((resolve) => {
      let settled = false;
      let rafId = 0;
      let rafCount = 0;
      const finish = () => {
        if (settled) return;
        settled = true;
        if (rafId) cancelAnimationFrame(rafId);
        el.removeEventListener("seeked", onSeeked);
        const timelinePos = timelineMsFromVideo(side, el.currentTime * 1000);
        setSideTime(side, timelinePos);
        resolve(timelinePos);
      };
      const onSeeked = () => finish();
      const settleWhenReady = () => {
        if (settled) return;
        const targetReached = Math.abs(el.currentTime - targetSec) < 0.03;
        if ((targetReached && el.readyState >= 2) || rafCount >= 4) {
          finish();
          return;
        }
        rafCount += 1;
        rafId = requestAnimationFrame(settleWhenReady);
      };
      el.addEventListener("seeked", onSeeked);
      try {
        el.playbackRate = 1;
        el.currentTime = targetSec;
        rafId = requestAnimationFrame(settleWhenReady);
      } catch {
        finish();
      }
    });
  });

  const seekSide = useCallbackRef((side: Side, timelineMs: number) => {
    void seekSideTo(side, timelineMs);
  });

  const pauseSide = useCallbackRef((side: Side) => {
    const el = videoForSide(side);
    el?.pause();
    if (el) el.playbackRate = 1;
    setSidePlaying(side, false);
  });

  const pausePlayback = useCallbackRef(() => {
    for (const side of SIDES) {
      videoForSide(side)?.pause();
      setSidePlaying(side, false);
    }
    resetPlaybackRates();
  });

  const playSide = useCallbackRef((side: Side, fromTimelineMs?: number): Promise<void> => {
    const el = videoForSide(side);
    const timelineDur = sideTimelineDurMs(side);
    if (!el || !isSidePlayable(side) || timelineDur <= 0) return Promise.resolve();

    const requestedTimelineMs = fromTimelineMs ?? sideTimesRef.current[side];
    const actualTimelineMs = timelineMsFromVideo(side, el.currentTime * 1000);
    const atEnd =
      el.ended ||
      requestedTimelineMs >= timelineDur - 40 ||
      actualTimelineMs >= timelineDur - 40;
    const startTimelineMs = atEnd
      ? 0
      : Math.max(0, Math.min(timelineDur - 1, requestedTimelineMs));

    return (async () => {
      el.pause();
      setSidePlaying(side, false);
      await seekSideTo(side, startTimelineMs);
      try {
        await el.play();
        setSidePlaying(side, true);
      } catch (err: unknown) {
        void err;
        setSidePlaying(side, false);
      }
    })();
  });

  const playBoth = useCallbackRef(() => {
    if (playBothInFlightRef.current) return;

    const playableSides = SIDES.filter((side) => {
      const el = videoForSide(side);
      return !!el && isSidePlayable(side) && sideTimelineDurMs(side) > 0;
    });
    if (playableSides.length === 0) return;

    const anyAtEnd = playableSides.some(sideAtEnd);
    const allAtEnd = playableSides.every(sideAtEnd);
    const startMs = anyAtEnd || allAtEnd ? 0 : sideTimesRef.current[activeSideRef.current];

    void (async () => {
      playBothInFlightRef.current = true;
      try {
        if (anyAtEnd || allAtEnd) {
          pausePlayback();
          for (const side of playableSides) {
            await playSide(side, 0);
          }
        } else {
          await Promise.all(
            playableSides.map((side) => {
              const timelineDur = sideTimelineDurMs(side);
              if (startMs >= timelineDur - 40) {
                seekSide(side, timelineDur);
                pauseSide(side);
                return Promise.resolve();
              }
              return playSide(side, startMs);
            }),
          );
        }
      } finally {
        playBothInFlightRef.current = false;
      }
    })();
  });

  const togglePlay = useCallback(() => {
    if (playingSidesRef.current.left || playingSidesRef.current.right) {
      pausePlayback();
    } else {
      playBoth();
    }
  }, []);

  const toggleSidePlay = (side: Side) => {
    selectSide(side);
    const el = videoForSide(side);
    if (playingSidesRef.current[side] && el && !el.paused && !el.ended) {
      pauseSide(side);
    } else {
      playSide(side);
    }
  };

  const tick = useCallback(() => {
    for (const side of SIDES) {
      const el = videoForSide(side);
      if (!el || !isSidePlayable(side)) continue;
      const dur = sideDurMs(side);

      if (!playingSidesRef.current[side]) continue;

      if (el.paused && !el.ended) {
        setSidePlaying(side, false);
        continue;
      }

      const videoMs = dur > 0 ? Math.min(el.currentTime * 1000, dur) : el.currentTime * 1000;
      const timelineMs = timelineMsFromVideo(side, videoMs);
      setSideTime(side, timelineMs);

      const timelineDur = sideTimelineDurMs(side);
      const atEnd =
        el.ended || sideVideoAtEnd(side, videoMs) || timelineMs >= timelineDur - 40;
      if (atEnd) {
        el.pause();
        el.playbackRate = 1;
        setSideTime(side, timelineDur || timelineMs);
        setSidePlaying(side, false);
      }
    }

    if (loop && activeSegId) {
      const seg = segments.find((x) => x.segment_id === activeSegId);
      if (seg) {
        const loopSide = seg.view === "both" ? activeSide : seg.view;
        if (playingSidesRef.current[loopSide] && sideTimesRef.current[loopSide] >= seg.end_ms) {
          seekSide(loopSide, seg.start_ms);
        }
      }
    }

    rafRef.current = requestAnimationFrame(tick);
  }, [loop, activeSegId, segments, activeSide, leftPlayable, rightPlayable]);

  useEffect(() => {
    rafRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafRef.current);
  }, [tick]);

  // Reset side clocks when switching events.
  useEffect(() => {
    if (!event) return;
    pausePlayback();
    activeSideRef.current = "left";
    setActiveSide("left");
    sideTimesRef.current = { ...ZERO_SIDE_TIMES };
    playingSidesRef.current = { ...ZERO_SIDE_PLAYING };
    setSideTimes({ ...ZERO_SIDE_TIMES });
    setPlayingSides({ ...ZERO_SIDE_PLAYING });
    setInMarks({ ...EMPTY_IN_MARKS });
    resetPlaybackRates();
    setMediaStartOffsets({ left: 0, right: 0 });
    setPlayableEndMs({ left: 0, right: 0 });
    mediaStartOffsetRef.current = { left: 0, right: 0 };
    playableEndRef.current = { left: 0, right: 0 };
    mediaInitRef.current = { left: false, right: false };
  }, [event?.event_id]);

  // ---- keyboard shortcuts ----
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (e.code === "Space") {
        e.preventDefault();
        togglePlay();
      } else if (e.key === "i" || e.key === "[") {
        const side = activeSideRef.current;
        const ms = sideTimesRef.current[side];
        setInMarks((prev) => ({ ...prev, [side]: ms }));
        message.info(`${side} mark in @ ${fmtMs(ms)}`);
      } else if (e.key === "o" || e.key === "]") {
        commitOut(activeSideRef.current);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  });

  const markIn = (side: Side) => {
    selectSide(side);
    const ms = sideTimesRef.current[side];
    setInMarks((prev) => ({ ...prev, [side]: ms }));
    message.info(`${side} mark in @ ${fmtMs(ms)}`);
  };

  const commitOut = (side: Side) => {
    selectSide(side);
    const outMs = sideTimesRef.current[side];
    const start = inMarks[side] ?? Math.max(0, outMs - 500);
    const lo = Math.min(start, outMs);
    const hi = Math.max(start, outMs);
    if (hi - lo < 60) {
      message.warning("Segment too short");
      return;
    }
    addSegment(lo, hi, side);
    setInMarks((prev) => ({ ...prev, [side]: null }));
  };

  const nextSegId = () => {
    let n = 1;
    const ids = new Set(segments.map((s) => s.segment_id));
    while (ids.has(`seg-${n}`)) n++;
    return `seg-${n}`;
  };

  const addSegment = (start: number, end: number, side: Side) => {
    if (!event) return;
    const id = nextSegId();
    const seg: ArcSegment = {
      event_id: event.event_id,
      segment_id: id,
      view: side,
      start_ms: Math.round(start),
      end_ms: Math.round(end),
      duration_ms: Math.round(end - start),
      reviewer: reviewer || null,
      reviewed_at: new Date().toISOString(),
    };
    setSegments((s) => [...s, seg]);
    setActiveSegId(id);
    setDirty(true);
  };

  const segmentsForSide = (side: Side) =>
    segments.filter((s) => s.view === side || s.view === "both");

  const updateSegmentsForSide = (side: Side, next: ArcSegment[]) => {
    setSegments((current) => [
      ...current.filter((s) => !(s.view === side || s.view === "both")),
      ...next,
    ]);
    setDirty(true);
  };

  const deleteSegment = (segId: string) => {
    setSegments((s) => s.filter((x) => x.segment_id !== segId));
    if (activeSegId === segId) setActiveSegId(null);
    setDirty(true);
  };

  const setSegView = (segId: string, view: ArcSegment["view"]) => {
    setSegments((s) =>
      s.map((x) => (x.segment_id === segId ? { ...x, view } : x)),
    );
    setDirty(true);
  };

  const jumpToSegment = (seg: ArcSegment) => {
    const side = seg.view === "both" ? activeSide : seg.view;
    selectSide(side);
    setActiveSegId(seg.segment_id);
    seekSide(side, seg.start_ms);
  };

  // ---- navigation: jump to the next unverified event for fast review ----
  const goNext = useCallback(async () => {
    if (!event) return;
    setAdvancing(true);
    try {
      const nextId = await fetchNextUnverified({
        event_id: event.event_id,
        sort_key: event.sort_key,
      });
      if (nextId) {
        navigate(`/verify/${nextId}`);
      } else {
        message.success("No more unverified events 🎉");
        navigate("/alarm-queue");
      }
    } catch {
      message.error("Could not load next event");
    } finally {
      setAdvancing(false);
    }
  }, [event, navigate, message]);

  // ---- save ----
  const handleVerdict = async (verdict: "correct" | "incorrect") => {
    if (!event) return;
    const who = reviewer || "oacs";
    setSaving(true);
    try {
      const updated = await submitVerdict(
        event.event_id,
        verdict,
        who,
        verdict === "incorrect" ? labelStudio.projectId : undefined,
      );
      setEvent(updated);
      if (verdict === "correct") {
        message.success("Marked correct. It stays out of the retraining batch.");
      } else {
        message.success(incorrectVerdictSuccessMessage(updated));
      }
    } catch {
      message.error("Could not save that decision");
    } finally {
      setSaving(false);
    }
  };

  const handleSave = async (advance = false) => {
    if (!event) return;
    if (!humanLabel) {
      message.warning("Select a clip-level label before saving.");
      return;
    }
    if (!reviewer) {
      message.warning("Set your reviewer name (top-right) before saving.");
      return;
    }
    setSaving(true);
    try {
      await saveSegments(event.event_id, segments, reviewer);
      const updated = await saveLabel(event.event_id, humanLabel, reviewer);
      setEvent(updated);
      setSegments(updated.arc_segments.map((s) => ({ ...s })));
      setDirty(false);
      message.success("Verification saved");
      if (advance) await goNext();
    } catch (e) {
      message.error("Save failed");
    } finally {
      setSaving(false);
    }
  };

  const handleRunVlm = async () => {
    if (!event) return;
    setAnalyzing(true);
    message.loading({
      content: "Running AI Validation (VLM) on each camera…",
      key: "vlm",
      duration: 0,
    });
    try {
      const updated = await runEventVlm(event.event_id);
      setEvent(updated);
      const sides = updated.model_prediction.sides;
      const parts = (["left", "right"] as const)
        .map((side) => {
          const s = sides?.[side];
          if (!s) return null;
          return `${side}: ${s.arc ? "arc" : "no arc"}`;
        })
        .filter(Boolean);
      message.success({
        content: parts.length
          ? parts.join(" · ")
          : `AI Validation: ${updated.model_prediction.label}`,
        key: "vlm",
      });
      setVlmModalOpen(true);
    } catch (e) {
      message.error({
        content: `AI Validation failed: ${(e as Error).message}`,
        key: "vlm",
      });
    } finally {
      setAnalyzing(false);
    }
  };

  const handleRunSparkDetection = async () => {
    if (!event) return;
    setDetectingSpark(true);
    message.loading({
      content: "Running spark dual-head detection…",
      key: "spark",
      duration: 0,
    });
    try {
      const updated = await runEventSparkDetection(event.event_id);
      setEvent(updated);
      const spark = sparkDetectionFor(updated);
      message.success({
        content:
          spark.status === "analyzed"
            ? spark.summary.detected
              ? `${spark.summary.peak_tier ?? "Spark"} (${Math.round((spark.summary.peak_tier_conf ?? spark.summary.max_spark_conf) * 100)}%)`
              : "No spark detection"
            : "Spark analysis finished",
        key: "spark",
      });
    } catch (e) {
      message.error({
        content: `Spark detection failed: ${(e as Error).message}`,
        key: "spark",
      });
    } finally {
      setDetectingSpark(false);
    }
  };

  const handleRunEquipmentDetection = async () => {
    if (!event) return;
    setDetectingEquipment(true);
    message.loading({
      content: `Running OHL equipment detector at ${Math.round(equipmentConfThreshold * 100)}% confidence…`,
      key: "ohl",
      duration: 0,
    });
    try {
      const updated = await runEventEquipmentDetection(event.event_id, equipmentConfThreshold);
      setEvent(updated);
      message.success({
        content:
          `OHL detector: ${updated.equipment_detection.summary.segment_count} segment(s), ` +
          `${updated.equipment_detection.summary.neutral_box_count ?? 0} neutral section prediction(s) ` +
          `${updated.equipment_detection.summary.annotated_frame_count ?? 0} saved frame(s) ` +
          `at ${Math.round(equipmentConfThreshold * 100)}%`,
        key: "ohl",
      });
    } catch (e) {
      message.error({ content: `OHL detector failed: ${(e as Error).message}`, key: "ohl" });
    } finally {
      setDetectingEquipment(false);
    }
  };

  const equipmentExportUrl = event ? equipmentDetectionsExportUrl(event.event_id) : "#";

  const buildSegmentsFromBoxes = (
    boxes: EquipmentDetectionBox[],
    side: Side,
  ): EquipmentDetectionSegment[] => {
    if (!boxes.length) return [];
    const timestamps = [...new Set(boxes.map((box) => box.timestamp_ms))].sort((a, b) => a - b);
    const groups: number[][] = [];
    let current = [timestamps[0]];
    for (const ts of timestamps.slice(1)) {
      if (ts - current[current.length - 1] <= 250) {
        current.push(ts);
      } else {
        groups.push(current);
        current = [ts];
      }
    }
    groups.push(current);

    return groups.flatMap((group) => {
      if (group.length < 2) return [];
      const groupTs = new Set(group);
      const groupBoxes = boxes.filter((box) => groupTs.has(box.timestamp_ms));
      const startMs = Math.max(0, group[0] - 80);
      const endMs = group[group.length - 1] + 120;
      const durationMs = Math.max(0, endMs - startMs);
      if (durationMs < 120) return [];
      const confidences = groupBoxes.map((box) => box.confidence);
      return [
        {
          side,
          class_name: boxes[0].class_name,
          start_ms: startMs,
          end_ms: endMs,
          duration_ms: durationMs,
          max_confidence: Math.max(...confidences),
          mean_confidence:
            confidences.reduce((sum, confidence) => sum + confidence, 0) /
            Math.max(1, confidences.length),
          frame_count: group.length,
          box_count: groupBoxes.length,
        },
      ];
    });
  };

  const detectionSegments = event
    ? (["left", "right"] as const).flatMap((side) => {
        const sideDetection = event.equipment_detection.sides[side];
        const storedSegments = sideDetection?.segments ?? [];
        const hasStoredNeutralSegments = storedSegments.some(
          (seg) => seg.class_name === "neutral section",
        );
        return [
          ...storedSegments,
          ...(hasStoredNeutralSegments
            ? []
            : buildSegmentsFromBoxes(sideDetection?.neutral_boxes ?? [], side)),
        ];
      })
    : [];
  const neutralSectionSegmentCount = detectionSegments.filter(
    (seg) => seg.class_name === "neutral section",
  ).length;
  const annotatedDetectionFrames = event
    ? (["left", "right"] as const).flatMap((side) =>
        (event.equipment_detection.sides[side]?.annotated_frames ?? []).map((frame) => ({
          ...frame,
          side,
        })),
      ).sort(
        (a, b) =>
          a.timestamp_ms - b.timestamp_ms ||
          a.side.localeCompare(b.side) ||
          a.frame_index - b.frame_index,
      )
    : ([] as EquipmentAnnotatedFrame[]);
  const detectionThreshold =
    event?.equipment_detection.confidence_threshold ?? equipmentConfThreshold;

  const sidePlaybackMs = (side: Side): number => {
    const el = videoForSide(side);
    if (el && Number.isFinite(el.currentTime)) return el.currentTime * 1000;
    return videoMsFromTimeline(side, sideTimesRef.current[side]);
  };

  const normalizedDetectionSegments = useMemo(() => {
    return detectionSegments.map((seg) => {
      const offset = mediaStartOffsets[seg.side];
      return {
        ...seg,
        start_ms: Math.max(0, seg.start_ms - offset),
        end_ms: Math.max(0, seg.end_ms - offset),
      };
    });
  }, [detectionSegments, mediaStartOffsets]);

  const sparkResult = event ? sparkDetectionFor(event) : null;

  const normalizedSparkSegments = useMemo(() => {
    if (!sparkResult) return [] as (SparkDetectionSegment & { side: Side; tier: string })[];
    return (["left", "right"] as const).flatMap((side) => {
      const segs = sparkResult.sides[side]?.segments ?? [];
      const boxes = sparkResult.sides[side]?.boxes ?? [];
      const offset = mediaStartOffsets[side];
      return segs.map((seg) => ({
        ...seg,
        side,
        tier: tierForSparkSegment(side, seg, boxes),
        start_ms: Math.max(0, seg.start_ms - offset),
        end_ms: Math.max(0, seg.end_ms - offset),
      }));
    });
  }, [sparkResult, mediaStartOffsets]);

  const showSuggestedSpark =
    !!event &&
    segments.length === 0 &&
    !dismissedSuggested &&
    normalizedSparkSegments.length > 0;

  const ganttDurationMs = Math.max(
    timelineDurationMs("left"),
    timelineDurationMs("right"),
    1,
  );

  const visibleSides: Side[] =
    laneView === "both" ? ["left", "right"] : [laneView];

  const equipmentRowLabels = useMemo(() => {
    const names = new Set<string>();
    for (const seg of normalizedDetectionSegments) names.add(seg.class_name);
    return [...names].sort();
  }, [normalizedDetectionSegments]);

  const ganttRows = useMemo(
    () => [...SPARK_TIER_LABELS, ...equipmentRowLabels, HUMAN_ARC_ROW],
    [equipmentRowLabels],
  );

  const ganttBars: GanttBar[] = useMemo(() => {
    if (!event || !sparkResult) return [];
    const bars: GanttBar[] = [];

    for (const seg of normalizedSparkSegments) {
      const offset = mediaStartOffsets[seg.side];
      const absStart = seg.start_ms + offset;
      const absEnd = seg.end_ms + offset;
      const boxes =
        sparkResult.sides[seg.side]?.boxes?.filter(
          (b) => b.timestamp_ms >= absStart - 1 && b.timestamp_ms <= absEnd + 1,
        ) ?? [];
      const peak = [...boxes].sort((a, b) => b.spark_conf - a.spark_conf)[0];
      bars.push({
        id: `spark-${seg.side}-${seg.start_ms}-${seg.end_ms}`,
        kind: "ai-spark",
        rowLabel: seg.tier,
        side: seg.side,
        start_ms: seg.start_ms,
        end_ms: seg.end_ms,
        tier: seg.tier,
        tierConf: peak?.tier_conf ?? null,
        sparkConf: seg.max_spark_conf,
        peakTs: peak?.timestamp_ms ?? null,
        frames: boxes,
      });
    }

    for (const seg of normalizedDetectionSegments) {
      bars.push({
        id: `eq-${seg.side}-${seg.class_name}-${seg.start_ms}`,
        kind: "ai-equipment",
        rowLabel: seg.class_name,
        side: seg.side,
        start_ms: seg.start_ms,
        end_ms: seg.end_ms,
        className: seg.class_name,
        sparkConf: seg.max_confidence,
      });
    }

    for (const seg of segments) {
      const side = seg.view === "both" ? "left" : seg.view;
      bars.push({
        id: `human-${seg.segment_id}`,
        kind: "human",
        rowLabel: HUMAN_ARC_ROW,
        side,
        start_ms: seg.start_ms,
        end_ms: seg.end_ms,
        segmentId: seg.segment_id,
      });
      if (seg.view === "both") {
        bars.push({
          id: `human-r-${seg.segment_id}`,
          kind: "human",
          rowLabel: HUMAN_ARC_ROW,
          side: "right",
          start_ms: seg.start_ms,
          end_ms: seg.end_ms,
          segmentId: seg.segment_id,
        });
      }
    }

    if (showSuggestedSpark) {
      for (const seg of normalizedSparkSegments) {
        bars.push({
          id: `suggest-${seg.side}-${seg.start_ms}`,
          kind: "suggested",
          rowLabel: seg.tier,
          side: seg.side,
          start_ms: seg.start_ms,
          end_ms: seg.end_ms,
          tier: seg.tier,
          sparkConf: seg.max_spark_conf,
        });
      }
    }

    return bars;
  }, [
    event,
    sparkResult,
    normalizedSparkSegments,
    normalizedDetectionSegments,
    segments,
    showSuggestedSpark,
    mediaStartOffsets,
  ]);

  const selectedBar = useMemo(
    () => ganttBars.find((b) => b.id === selectedBarId && b.kind !== "suggested") ?? null,
    [ganttBars, selectedBarId],
  );

  const sparkGalleryFrames = useMemo(() => {
    if (!event || !sparkResult) return [];
    return (["left", "right"] as const).flatMap((side) =>
      (sparkResult.sides[side]?.annotated_frames ?? []).map((frame) => ({
        ...frame,
        side,
        source: "spark" as const,
      })),
    );
  }, [event, sparkResult]);

  const galleryFrames = useMemo(() => {
    const equip = annotatedDetectionFrames.map((frame) => ({ ...frame, source: "equipment" as const }));
    return [...sparkGalleryFrames, ...equip].sort(
      (a, b) => a.timestamp_ms - b.timestamp_ms || a.side.localeCompare(b.side),
    );
  }, [annotatedDetectionFrames, sparkGalleryFrames]);

  const acceptSuggestedSpark = () => {
    if (!event || !showSuggestedSpark) return;
    let n = 1;
    const ids = new Set(segments.map((s) => s.segment_id));
    const nextSeg = () => {
      while (ids.has(`seg-${n}`)) n++;
      const id = `seg-${n}`;
      ids.add(id);
      n++;
      return id;
    };
    const who = reviewer || null;
    const now = new Date().toISOString();
    const next = normalizedSparkSegments.map((seg) => ({
      event_id: event.event_id,
      segment_id: nextSeg(),
      view: seg.side,
      start_ms: Math.round(seg.start_ms),
      end_ms: Math.round(seg.end_ms),
      duration_ms: Math.round(seg.end_ms - seg.start_ms),
      reviewer: who,
      reviewed_at: now,
    }));
    setSegments(next);
    setDirty(true);
    setDismissedSuggested(true);
    message.success(`Accepted ${next.length} suggested arc segment(s) — save when ready.`);
  };

  const pctOfGantt = (ms: number) =>
    `${((ms / ganttDurationMs) * 100).toFixed(3)}%`;

  const timeAtRail = (side: Side, clientX: number) => {
    const r = railRefs.current[side]?.getBoundingClientRect();
    if (!r) return 0;
    const dur = timelineDurationMs(side);
    return Math.max(0, Math.min(dur, ((clientX - r.left) / r.width) * dur));
  };

  const selectGanttBar = (bar: GanttBar, seek = true) => {
    if (bar.kind === "suggested") return;
    setSelectedBarId(bar.id);
    selectSide(bar.side);
    if (bar.kind === "human" && bar.segmentId) setActiveSegId(bar.segmentId);
    if (seek) seekSide(bar.side, bar.start_ms);
  };

  const rowColor = (label: string) =>
    SPARK_ROW_COLOR[label] ?? EQUIPMENT_ROW_COLOR[label] ?? "#1677ff";

  const sortBoxesForPairing = (boxes: EquipmentDetectionBox[]) =>
    [...boxes].sort(
      (a, b) =>
        a.xywh_norm[0] - b.xywh_norm[0] ||
        a.xywh_norm[1] - b.xywh_norm[1] ||
        b.confidence - a.confidence,
    );

  const interpolateBox = (
    from: EquipmentDetectionBox,
    to: EquipmentDetectionBox,
    ratio: number,
    timestampMs: number,
  ): EquipmentDetectionBox => {
    const lerp = (a: number, b: number) => a + (b - a) * ratio;
    return {
      ...from,
      frame_index: Math.round(lerp(from.frame_index, to.frame_index)),
      timestamp_ms: Math.round(timestampMs),
      confidence: lerp(from.confidence, to.confidence),
      xyxy_px: from.xyxy_px.map((v, i) => lerp(v, to.xyxy_px[i])) as EquipmentDetectionBox["xyxy_px"],
      xywh_norm: from.xywh_norm.map((v, i) =>
        Math.max(0, Math.min(1, lerp(v, to.xywh_norm[i]))),
      ) as EquipmentDetectionBox["xywh_norm"],
      track_id: from.track_id ?? to.track_id ?? null,
    };
  };

  const smoothedBoxes = (side: Side, boxes: EquipmentDetectionBox[]): EquipmentDetectionBox[] => {
    if (detectingEquipment) return [];
    if (!event) return [];
    const className = boxes[0]?.class_name;
    if (!className) return [];
    const sideMs = sidePlaybackMs(side);
    const timestamps = [...new Set(boxes.map((box) => box.timestamp_ms))].sort((a, b) => a - b);
    const boxesAt = (ts: number) =>
      sortBoxesForPairing(boxes.filter((box) => box.timestamp_ms === ts));

    const activeSegment = detectionSegments.find(
      (seg) =>
        seg.side === side &&
        seg.class_name === className &&
        sideMs >= seg.start_ms &&
        sideMs <= seg.end_ms,
    );
    if (!activeSegment) return [];

    const segmentTimestamps = timestamps.filter(
      (ts) => ts >= activeSegment.start_ms && ts <= activeSegment.end_ms,
    );
    if (segmentTimestamps.length > 0) {
      const prevTs = [...segmentTimestamps].reverse().find((ts) => ts <= sideMs);
      const nextTs = segmentTimestamps.find((ts) => ts >= sideMs);
      if (prevTs === undefined) return boxesAt(segmentTimestamps[0]);
      if (nextTs === undefined) return boxesAt(segmentTimestamps[segmentTimestamps.length - 1]);
      if (prevTs === nextTs) return boxesAt(prevTs);

      const prevBoxes = boxesAt(prevTs);
      const nextBoxes = boxesAt(nextTs);
      const pairCount = Math.min(prevBoxes.length, nextBoxes.length);
      if (pairCount > 0) {
        const ratio = (sideMs - prevTs) / Math.max(1, nextTs - prevTs);
        return Array.from({ length: pairCount }, (_, i) =>
          interpolateBox(prevBoxes[i], nextBoxes[i], ratio, sideMs),
        );
      }
    }
    return [];
  };

  const handleComment = async () => {
    if (!event || !commentText.trim()) return;
    const updated = await addComment(
      event.event_id,
      commentText.trim(),
      reviewer || "anonymous",
    );
    setEvent(updated);
    setCommentText("");
    message.success("Comment added");
  };

  const onLoadedMeta = (which: Side) => () => {
    const el = which === "left" ? leftRef.current : rightRef.current;
    if (!el) return;
    const ms = el.duration * 1000;
    if (which === "left") {
      leftDur.current = ms;
      setLeftDurationMs(ms);
    } else {
      rightDur.current = ms;
      setRightDurationMs(ms);
    }
  };

  const onLoadedData = (which: Side) => () => {
    refreshPlayableExtents(which);
    initMediaTimeline(which);
  };

  const onVideoProgress = (which: Side) => () => {
    refreshPlayableExtents(which);
  };

  const sideFinished = (side: Side) => {
    const d = sideTimelineDurMs(side);
    return d > 0 && sideTimes[side] >= d - 30;
  };

  const labelEncouragesSegments = humanLabel === "True Arc";

  const inspSparkFrames = useMemo(() => {
    if (!selectedBar || selectedBar.kind !== "ai-spark" || !sparkResult) return [];
    const side = selectedBar.side;
    const all = sparkResult.sides[side]?.annotated_frames ?? [];
    const off = mediaStartOffsets[side];
    const inBar = all.filter((f) => {
      const t = f.timestamp_ms;
      return t >= selectedBar.start_ms + off - 80 && t <= selectedBar.end_ms + off + 80;
    });
    const frames = inBar.length ? inBar : all;
    return frames.map((f) => ({ ...f, url: mediaUrl(f.image_path) }));
  }, [selectedBar, sparkResult, mediaStartOffsets]);

  useEffect(() => {
    setInspFrameIdx(0);
  }, [selectedBarId]);

  useEffect(() => {
    if (selectedBarId || !ganttBars.length) return;
    const firstSpark = ganttBars.find((b) => b.kind === "ai-spark");
    if (firstSpark) {
      setSelectedBarId(firstSpark.id);
      selectSide(firstSpark.side);
    }
  }, [ganttBars, selectedBarId]);

  const inspFrame = inspSparkFrames[Math.min(inspFrameIdx, Math.max(0, inspSparkFrames.length - 1))];
  const stagedBars = useMemo(
    () => ganttBars.filter((b) => b.kind === "human" || b.kind === "staged"),
    [ganttBars],
  );

  const inspectorVlmLine = useMemo(() => {
    if (!selectedBar || selectedBar.kind !== "ai-spark" || !event) return null;
    const sidePred = event.model_prediction.sides?.[selectedBar.side];
    if (!sidePred || sidePred.arc === null) return "VLM validation not run";
    const verb = sidePred.arc ? "holds" : "does not hold";
    return sidePred.evidence ? `${verb}: ${sidePred.evidence}` : modelArcText(sidePred.arc);
  }, [selectedBar, event]);

  if (loading) {
    return (
      <PageContainer header={{ title: "Verification" }}>
        <div style={{ textAlign: "center", padding: 80 }}>
          <Spin size="large" />
        </div>
      </PageContainer>
    );
  }

  if (!event) {
    return (
      <PageContainer header={{ title: "Verification" }}>
        <Empty description="No event selected. Open one from the Alarm Queue." />
        <div style={{ textAlign: "center" }}>
          <Button type="primary" onClick={() => navigate("/alarm-queue")}>
            Go to Alarm Queue
          </Button>
        </div>
      </PageContainer>
    );
  }

  const videoPanel = (side: Side) => {
    const playable = isSidePlayable(side);
    const baseUrl = mediaUrl(side === "left" ? event.left_mp4 : event.right_mp4);
    const url = baseUrl || "";
    const ref = side === "left" ? leftRef : rightRef;
    const sideDur = sideTimelineDurMs(side);
    const finished = sideFinished(side);
    const sideDetection = event.equipment_detection.sides[side];
    const equipmentBoxes = smoothedBoxes(side, sideDetection?.boxes ?? []);
    const neutralBoxes = smoothedBoxes(side, sideDetection?.neutral_boxes ?? []);
    const renderedBoxes = [...equipmentBoxes, ...neutralBoxes];
    const selected = activeSide === side;
    const mediaError = mediaErrors[side];
    return (
      <div
        className="video-frame"
        ref={(el) => {
          videoWrapRefs.current[side] = el;
        }}
        onClick={() => selectSide(side)}
        style={{
          aspectRatio: "16 / 9",
          background: "#000",
          boxShadow: selected ? "0 0 0 2px #1677ff" : undefined,
          cursor: "pointer",
        }}
      >
        <span className="video-badge">
          {side === "left" ? "LEFT" : "RIGHT"}
          {sideDur > 0 ? ` · ${fmtMs(sideDur)}` : ""}
          {selected ? " · ACTIVE" : ""}
        </span>
        {playable ? (
          <>
            <video
              key={`${event.event_id}-${side}`}
              ref={ref}
              src={url}
              preload="auto"
              playsInline
              muted
              onLoadedMetadata={() => {
                setMediaErrors((prev) => (prev[side] ? { ...prev, [side]: null } : prev));
                onLoadedMeta(side)();
              }}
              onLoadedData={onLoadedData(side)}
              onProgress={onVideoProgress(side)}
              onError={() => {
                const el = videoForSide(side);
                const code = el?.error?.code;
                const detail = code ? `Media error code ${code}` : "Media failed to load";
                setMediaErrors((prev) => ({ ...prev, [side]: detail }));
                setSidePlaying(side, false);
              }}
              onTimeUpdate={() => {
                const el = videoForSide(side);
                if (!el || !playingSidesRef.current[side]) return;
                setSideTime(side, timelineMsFromVideo(side, el.currentTime * 1000));
              }}
              onPlay={() => setSidePlaying(side, true)}
              onPause={() => setSidePlaying(side, false)}
              onEnded={() => {
                setSideTime(side, sideTimelineDurMs(side) || sideTimesRef.current[side]);
                setSidePlaying(side, false);
              }}
              style={{ width: "100%", height: "100%", objectFit: "contain" }}
            />
            {renderedBoxes.map((box, i) => {
              const [cx, cy, w, h] = box.xywh_norm;
              const isNeutral = box.class_name === "neutral section";
              return (
                <div
                  key={`${event.equipment_detection.analyzed_at}-${box.class_name}-${box.frame_index}-${i}`}
                  className={isNeutral ? "equipment-bbox neutral-bbox" : "equipment-bbox"}
                  style={{
                    left: `${(cx - w / 2) * 100}%`,
                    top: `${(cy - h / 2) * 100}%`,
                    width: `${w * 100}%`,
                    height: `${h * 100}%`,
                  }}
                >
                  <span
                    className={
                      isNeutral
                        ? "equipment-bbox-label neutral-bbox-label"
                        : "equipment-bbox-label"
                    }
                  >
                    {box.class_name} {(box.confidence * 100).toFixed(0)}%
                  </span>
                </div>
              );
            })}
            {finished && (
              <div className="video-ended-overlay">
                <Tag color="default" style={{ margin: 0 }}>
                  Clip ended
                </Tag>
              </div>
            )}
            {mediaError && (
              <div className="video-ended-overlay">
                <Space direction="vertical" align="center" size={4}>
                  <Tag color="error" style={{ margin: 0 }}>
                    Media error
                  </Tag>
                  <Typography.Text style={{ color: "#fff", fontSize: 12 }}>
                    {mediaError}
                  </Typography.Text>
                </Space>
              </div>
            )}
          </>
        ) : (
          <div
            style={{
              height: "100%",
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              color: "#fff",
              gap: 8,
            }}
          >
            <Tag color="error">Media unavailable</Tag>
            <Typography.Text style={{ color: "#bbb", fontSize: 12 }}>
              Zero-byte or missing {side} clip
            </Typography.Text>
          </div>
        )}
      </div>
    );
  };

  const railCls = dark ? "arc-rail arc-rail-dark" : "arc-rail";

  const pctOnSide = (side: Side, ms: number) => {
    const dur = timelineDurationMs(side) || 1;
    return `${((ms / dur) * 100).toFixed(3)}%`;
  };

  const stepBothFrames = (dir: number) => {
    pausePlayback();
    for (const side of visibleSides) {
      const dur = timelineDurationMs(side);
      const next = Math.max(0, Math.min(dur, sideTimes[side] + dir * (1000 / 25)));
      seekSide(side, next);
    }
  };

  const onRailMouseDown = (side: Side) => (e: React.MouseEvent) => {
    e.preventDefault();
    selectSide(side);
    const startX = e.clientX;
    const startT = timeAtRail(side, e.clientX);
    let moved = false;
    const move = (ev: MouseEvent) => {
      if (Math.abs(ev.clientX - startX) > 4) moved = true;
      if (!moved) return;
      const t = timeAtRail(side, ev.clientX);
      setTimelineSel({ side, start_ms: Math.min(startT, t), end_ms: Math.max(startT, t) });
    };
    const up = (ev: MouseEvent) => {
      if (!moved) seekSide(side, timeAtRail(side, ev.clientX));
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  };

  const dotDragRail = (side: Side) => (e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    const move = (ev: MouseEvent) => seekSide(side, timeAtRail(side, ev.clientX));
    const up = () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  };

  const addTimelineSelection = () => {
    if (!timelineSel) {
      message.warning("Drag a range on a timeline rail first.");
      return;
    }
    const { side, start_ms, end_ms } = timelineSel;
    if (end_ms - start_ms < 60) {
      message.warning("Segment too short");
      return;
    }
    addSegment(start_ms, end_ms, side);
    setTimelineSel(null);
  };

  const railBlock = (side: Side, last: boolean) => {
    const dur = timelineDurationMs(side);
    const tickStep = dur <= 8000 ? 1000 : Math.ceil(dur / 6 / 1000) * 1000;
    const ticks = Array.from({ length: Math.floor(dur / tickStep) + 1 }, (_, i) => i * tickStep);
    return (
      <div
        ref={(el) => {
          railRefs.current[side] = el;
        }}
        className={railCls}
        style={{
          height: 36,
          cursor: "crosshair",
          marginBottom: last ? 0 : 4,
          overflow: "visible",
          background: side === "left" ? "rgba(255, 77, 79, 0.2)" : "rgba(82, 196, 26, 0.2)",
        }}
        onMouseDown={onRailMouseDown(side)}
      >
        {ticks.map((ms) => (
          <div
            key={ms}
            style={{
              position: "absolute",
              top: 0,
              bottom: 0,
              left: pctOnSide(side, ms),
              width: 1,
              background: dark ? "#4a4a4a" : ms % 2000 === 0 ? "#b0b0b0" : "#cfcfcf",
              pointerEvents: "none",
            }}
          />
        ))}
        {segmentsForSide(side).map((seg) => (
          <div
            key={seg.segment_id}
            className={`vp-bar vp-bar-human${seg.segment_id === activeSegId ? " vp-bar-selected" : ""}`}
            style={{
              position: "absolute",
              top: 6,
              height: 24,
              left: pctOnSide(side, seg.start_ms),
              width: pctOnSide(side, seg.end_ms - seg.start_ms),
              backgroundColor: "#1677ff",
              opacity: 0.75,
            }}
            onClick={(e) => {
              e.stopPropagation();
              jumpToSegment(seg);
              setSelectedBarId(`human-${seg.segment_id}`);
            }}
          />
        ))}
        {showSuggestedSpark &&
          normalizedSparkSegments
            .filter((s) => s.side === side)
            .map((seg) => (
              <Tooltip key={`sg-${seg.start_ms}`} title="Suggested from spark detection">
                <div
                  style={{
                    position: "absolute",
                    top: 6,
                    height: 12,
                    left: pctOnSide(side, seg.start_ms),
                    width: pctOnSide(side, seg.end_ms - seg.start_ms),
                    borderRadius: 4,
                    background:
                      "repeating-linear-gradient(45deg, #ffc53d 0 4px, rgba(255,197,61,.2) 4px 8px)",
                    pointerEvents: "none",
                  }}
                />
              </Tooltip>
            ))}
        {timelineSel?.side === side && (
          <div
            style={{
              position: "absolute",
              top: 0,
              bottom: 0,
              left: pctOnSide(side, timelineSel.start_ms),
              width: pctOnSide(side, timelineSel.end_ms - timelineSel.start_ms),
              background: "rgba(22,119,255,.16)",
              borderLeft: "2px solid #1677ff",
              borderRight: "2px solid #1677ff",
              pointerEvents: "none",
            }}
          />
        )}
        <div
          style={{
            position: "absolute",
            top: 0,
            bottom: 0,
            left: pctOnSide(side, sideTimes[side]),
            width: 2,
            background: side === "left" ? "#ff4d4f" : "#52c41a",
            pointerEvents: "none",
            zIndex: 6,
          }}
        />
        <div
          className="vp-grab-dot"
          onMouseDown={dotDragRail(side)}
          style={{
            left: pctOnSide(side, sideTimes[side]),
            top: side === "left" ? -14 : undefined,
            bottom: side === "right" ? -14 : undefined,
            background: side === "left" ? "#ff4d4f" : "#52c41a",
          }}
        />
      </div>
    );
  };

  const lsTaskUrl =
    labelStudio.openUrl && event.retrain?.task_id
      ? `${labelStudio.openUrl}?task=${event.retrain.task_id}`
      : null;

  return (
    <PageContainer
      header={{
        title: (
          <Space>
            <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate("/alarm-queue")} />
            <span>Event {event.event_id}</span>
            {event.verification_status === "verified" ? (
              <Badge status="success" text={event.reviewer ? `Verified by ${event.reviewer}` : "Verified"} />
            ) : (
              <Badge status="default" text="Unverified" />
            )}
            {sparkResult?.summary.detected && (
              <Tag color={sparkTierColor(sparkResult.summary.peak_tier)}>{formatQueueAiLabel(event)}</Tag>
            )}
          </Space>
        ),
        breadcrumb: {
          items: [{ title: "OACS" }, { title: "Verification" }, { title: event.event_id }],
        },
        extra: [
          showSuggestedSpark ? (
            <Button key="accept" type="primary" onClick={acceptSuggestedSpark}>
              Accept suggested arcs
            </Button>
          ) : null,
          <Button
            key="spark"
            icon={<ThunderboltFilled />}
            loading={detectingSpark}
            onClick={handleRunSparkDetection}
          >
            Run spark detection
          </Button>,
          <Button key="vlm" icon={<ExperimentOutlined />} loading={analyzing} onClick={handleRunVlm}>
            AI Validation
          </Button>,
          <Button key="info" icon={<InfoCircleOutlined />} onClick={() => setClipInfoOpen(true)}>
            Clip info
          </Button>,
          <Button key="next" icon={<StepForwardOutlined />} loading={advancing} onClick={goNext}>
            Next unverified
          </Button>,
        ],
      }}
    >
      <Row gutter={[12, 12]}>
        <Col xs={24} lg={16}>
          <Card size="small" title={`Video — ${laneView === "both" ? "Both" : laneView === "left" ? "Left" : "Right"}`} style={{ marginBottom: 12 }}>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              {visibleSides.map((side) => (
                <div key={side} style={{ flex: "1 1 0", minWidth: 240, maxWidth: laneView === "both" ? undefined : "calc(50% - 5px)" }}>
                  {videoPanel(side)}
                </div>
              ))}
            </div>
          </Card>

          <Card size="small" style={{ marginBottom: 12 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <Button
                type="primary"
                icon={playing ? <PauseCircleFilled /> : <PlayCircleFilled />}
                onClick={togglePlay}
              >
                {playing ? "Pause both" : "Play both"}
              </Button>
              <Tooltip title="Loop selected arc segment">
                <Button icon={<RetweetOutlined />} type={loop ? "primary" : "default"} onClick={() => setLoop((l) => !l)} />
              </Tooltip>
              <Button icon={<StepBackwardOutlined />} onClick={() => stepBothFrames(-1)}>
                Previous frame
              </Button>
              <Button icon={<StepForwardOutlined />} onClick={() => stepBothFrames(1)}>
                Next frame
              </Button>
              <Typography.Text style={{ fontVariantNumeric: "tabular-nums" }}>
                {fmtMs(activeMs)} / {fmtMs(timelineDurationMs(activeSide))}
              </Typography.Text>
              <div style={{ flex: 1 }} />
              <Segmented
                value={laneView}
                onChange={(v) => {
                  setLaneView(v as LaneFilter);
                  if (v !== "both") selectSide(v as Side);
                }}
                options={[
                  { label: "Both", value: "both" },
                  { label: "Left", value: "left" },
                  { label: "Right", value: "right" },
                ]}
              />
            </div>
          </Card>

          <Card size="small" title="Timeline — human arc segments" style={{ marginBottom: 12 }}>
            {showSuggestedSpark && (
              <Alert
                type="info"
                showIcon
                style={{ marginBottom: 8 }}
                message="Spark model suggested arc windows (dashed). Accept copies them into editable segments without saving."
                action={
                  <Space>
                    <Button size="small" type="primary" onClick={acceptSuggestedSpark}>
                      Accept
                    </Button>
                    <Button size="small" onClick={() => setDismissedSuggested(true)}>
                      Dismiss
                    </Button>
                  </Space>
                }
              />
            )}
            <div style={{ display: "grid", gridTemplateColumns: `${LABEL_COL}px 1fr`, columnGap: COL_GAP }}>
              <div>
                {visibleSides.map((side, idx) => (
                  <div
                    key={side}
                    style={{
                      display: "grid",
                      gridTemplateColumns: "56px 36px",
                      columnGap: 12,
                      alignItems: "center",
                      height: 36,
                      marginBottom: idx === visibleSides.length - 1 ? 0 : 4,
                    }}
                  >
                    <span style={{ fontSize: 12, fontWeight: 700, color: side === "left" ? "#ff4d4f" : "#52c41a" }}>
                      {side === "left" ? "LEFT" : "RIGHT"}
                    </span>
                    <Button
                      icon={playingSides[side] ? <PauseCircleFilled /> : <PlayCircleFilled />}
                      onClick={() => toggleSidePlay(side)}
                      style={{ height: 36, width: 36, padding: 0 }}
                      disabled={!isSidePlayable(side)}
                    />
                  </div>
                ))}
              </div>
              <div style={{ position: "relative" }}>
                {visibleSides.map((side, idx) => railBlock(side, idx === visibleSides.length - 1))}
              </div>
            </div>
            <Space wrap style={{ marginTop: 8 }}>
              <Button onClick={() => markIn(activeSide)}>Mark in</Button>
              <Button onClick={() => commitOut(activeSide)}>Mark out</Button>
              <Button type="primary" onClick={addTimelineSelection}>
                + Add selection
              </Button>
            </Space>
          </Card>

          <Card size="small" title="All detections (spark + OHL)" style={{ marginBottom: 12 }}>
            <div style={{ display: "grid", gridTemplateColumns: `${LABEL_COL}px 1fr`, columnGap: COL_GAP }}>
              <div>
                {ganttRows.map((row) => (
                  <div
                    key={row}
                    style={{
                      height: 44,
                      display: "flex",
                      alignItems: "center",
                      gap: 8,
                      fontSize: 12,
                      fontWeight: 600,
                      borderBottom: `1px solid ${dark ? "#262626" : "#f0f0f0"}`,
                    }}
                  >
                    <span style={{ width: 8, height: 8, borderRadius: 2, background: rowColor(row), flex: "none" }} />
                    <span>{row}</span>
                  </div>
                ))}
              </div>
              <div style={{ position: "relative" }}>
                {ganttRows.map((row) => (
                  <div
                    key={row}
                    style={{
                      position: "relative",
                      height: 44,
                      borderBottom: `1px solid ${dark ? "#262626" : "#f0f0f0"}`,
                    }}
                  >
                    {visibleSides.map((side) => (
                      <div
                        key={side}
                        className="vp-lane"
                        style={{
                          position: "relative",
                          height: visibleSides.length === 2 ? "50%" : "100%",
                          background: side === "left" ? "rgba(255, 77, 79, 0.15)" : "rgba(82, 196, 26, 0.15)",
                        }}
                      >
                        <span style={{ position: "absolute", left: 2, top: 1, fontSize: 8.5, color: "#b8b8b8" }}>
                          {side === "left" ? "L" : "R"}
                        </span>
                        {ganttBars
                          .filter((b) => b.rowLabel === row && b.side === side)
                          .map((bar) => (
                            <Tooltip
                              key={bar.id}
                              title={`${bar.rowLabel} · ${bar.side} · ${fmtMs(bar.start_ms)}–${fmtMs(bar.end_ms)}`}
                            >
                              <div
                                onClick={() => {
                                  if (suppressBarClickRef.current === bar.id) {
                                    suppressBarClickRef.current = null;
                                    return;
                                  }
                                  selectGanttBar(bar);
                                }}
                                className={`vp-bar vp-bar-${bar.kind === "human" ? "human" : bar.kind === "suggested" ? "staged" : "ai"}${bar.id === selectedBarId ? " vp-bar-selected" : ""}`}
                                style={{
                                  left: pctOfGantt(bar.start_ms),
                                  width: pctOfGantt(bar.end_ms - bar.start_ms),
                                  top: visibleSides.length === 2 ? 3 : 6,
                                  height: visibleSides.length === 2 ? "calc(100% - 6px)" : "calc(100% - 12px)",
                                  backgroundColor:
                                    bar.kind === "suggested"
                                      ? undefined
                                      : bar.kind === "human"
                                        ? rowColor(row)
                                        : rowColor(bar.rowLabel),
                                  color: bar.kind === "suggested" ? rowColor(bar.rowLabel) : undefined,
                                  opacity: bar.kind === "suggested" ? 1 : 0.9,
                                }}
                              >
                                <span className="vp-bar-tag">{side === "left" ? "L" : "R"}</span>
                              </div>
                            </Tooltip>
                          ))}
                      </div>
                    ))}
                  </div>
                ))}
                {visibleSides.map((side) => (
                  <div
                    key={`ph-${side}`}
                    style={{
                      position: "absolute",
                      top: 0,
                      bottom: 0,
                      left: pctOnSide(side, sideTimes[side]),
                      width: side === "right" ? 0 : 2,
                      borderLeft: side === "right" ? "2px dashed #52c41a" : undefined,
                      background: side === "left" ? "#ff4d4f" : undefined,
                      opacity: 0.5,
                      pointerEvents: "none",
                      zIndex: 5,
                    }}
                  />
                ))}
              </div>
            </div>
          </Card>

          <Card size="small" title="Detected frames" style={{ marginBottom: 12 }}>
            {galleryFrames.length === 0 ? (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                Run spark or OHL detection to populate saved inference frames.
              </Typography.Text>
            ) : (
              <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
                {visibleSides.map((side) => (
                  <div key={side} style={{ flex: "1 1 0", minWidth: 160 }}>
                    <Typography.Text strong style={{ fontSize: 12, display: "block", marginBottom: 6 }}>
                      {side === "left" ? "LEFT" : "RIGHT"}
                    </Typography.Text>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      {galleryFrames
                        .filter((f) => f.side === side)
                        .map((frame) => (
                          <button
                            key={`${frame.source}-${frame.side}-${frame.frame_index}`}
                            type="button"
                            onClick={() => {
                              selectSide(frame.side);
                              seekSide(frame.side, timelineMsFromVideo(frame.side, frame.timestamp_ms));
                              if (frame.source === "spark") {
                                const match = ganttBars.find(
                                  (b) =>
                                    b.kind === "ai-spark" &&
                                    b.side === frame.side &&
                                    frame.timestamp_ms >=
                                      b.start_ms + mediaStartOffsets[frame.side] - 40 &&
                                    frame.timestamp_ms <= b.end_ms + mediaStartOffsets[frame.side] + 40,
                                );
                                if (match) setSelectedBarId(match.id);
                              }
                            }}
                            style={{
                              width: 148,
                              padding: 0,
                              border: "1px solid #d9d9d9",
                              borderRadius: 6,
                              overflow: "hidden",
                              background: "transparent",
                              cursor: "pointer",
                            }}
                          >
                            <img
                              src={mediaUrl(frame.image_path)}
                              alt={`${frame.side} frame ${frame.frame_index}`}
                              height={84}
                              style={{ display: "block", width: "100%", objectFit: "cover" }}
                            />
                            <div style={{ fontSize: 10, color: "#8c8c8c", padding: "2px 4px" }}>
                              {frame.source === "spark" ? "Spark" : "OHL"} · {fmtMs(frame.timestamp_ms)}
                            </div>
                          </button>
                        ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </Col>

        <Col xs={24} lg={8}>
          <div className="vp-inspector-column">
            <Card
              size="small"
              className="vp-inspector-card"
              title={null}
              extra={
                selectedBar ? (
                  <Button size="small" type="text" icon={<CloseOutlined />} onClick={() => setSelectedBarId(null)} />
                ) : null
              }
            >
              {!selectedBar ? (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  Click a gantt bar or gallery frame — the inspector follows your selection (mockup v5).
                </Typography.Text>
              ) : (
                <Space direction="vertical" style={{ width: "100%" }} size={14}>
                  <div>
                    <Typography.Text className="vp-inspector-kicker">
                      {selectedBar.kind === "ai-spark"
                        ? "AI detection"
                        : selectedBar.kind === "ai-equipment"
                          ? "Equipment detection"
                          : "Human bar"}
                    </Typography.Text>
                    <Typography.Title level={5} style={{ margin: "4px 0 0" }}>
                      {selectedBar.rowLabel}
                    </Typography.Title>
                    <Tag style={{ marginTop: 6 }} color={selectedBar.side === "left" ? "red" : "green"}>
                      {selectedBar.side === "left" ? "LEFT" : "RIGHT"}
                    </Tag>
                  </div>

                  {selectedBar.kind === "ai-spark" && inspFrame && (
                    <>
                      <div className="vp-inspector-frame">
                        <img
                          src={inspFrame.url}
                          alt={`${selectedBar.side} frame ${inspFrame.frame_index}`}
                          onClick={() => setFrameZoomOpen(true)}
                        />
                      </div>
                      <Space wrap size={8}>
                        <Button
                          size="small"
                          icon={<StepBackwardOutlined />}
                          disabled={inspFrameIdx <= 0}
                          onClick={() => setInspFrameIdx((i) => Math.max(0, i - 1))}
                        />
                        <Button
                          size="small"
                          icon={<StepForwardOutlined />}
                          disabled={inspFrameIdx >= inspSparkFrames.length - 1}
                          onClick={() =>
                            setInspFrameIdx((i) => Math.min(inspSparkFrames.length - 1, i + 1))
                          }
                        />
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          Frame {inspFrame.frame_index} · {fmtMs(inspFrame.timestamp_ms)}
                        </Typography.Text>
                      </Space>
                      <Typography.Paragraph style={{ margin: 0, fontSize: 13 }}>
                        {selectedBar.rowLabel}, confidence base{" "}
                        {(selectedBar.sparkConf ?? 0).toFixed(2)} × tier{" "}
                        {(selectedBar.tierConf ?? 0).toFixed(2)}
                        <br />
                        timestamp = {fmtMs(selectedBar.start_ms)}
                      </Typography.Paragraph>
                      {inspectorVlmLine && (
                        <Typography.Text type="secondary" style={{ fontSize: 12, display: "block" }}>
                          VLM — {inspectorVlmLine}
                        </Typography.Text>
                      )}
                    </>
                  )}

                  {selectedBar.kind === "ai-equipment" && (
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      Equipment bars are not VLM-validated. Select a spark bar for tier/frame review.
                    </Typography.Text>
                  )}

                  {selectedBar.kind === "human" && selectedBar.segmentId && (
                    <Button danger size="small" icon={<DeleteOutlined />} onClick={() => deleteSegment(selectedBar.segmentId!)}>
                      Remove human bar
                    </Button>
                  )}

                  {(selectedBar.kind === "ai-spark" || selectedBar.kind === "ai-equipment") && (
                    <>
                      <Divider style={{ margin: "4px 0" }} />
                      <Typography.Text className="vp-inspector-kicker">Is this detection correct?</Typography.Text>
                      <LabelStudioProjectSelect
                        size="small"
                        value={labelStudio.projectId}
                        onChange={labelStudio.setProjectId}
                      />
                      <Space wrap>
                        <Button
                          type="primary"
                          icon={<CheckOutlined />}
                          loading={saving}
                          onClick={() => handleVerdict("correct")}
                        >
                          Correct
                        </Button>
                        <Button
                          danger
                          icon={<CloseOutlined />}
                          loading={saving}
                          onClick={() => handleVerdict("incorrect")}
                        >
                          Incorrect → LS
                        </Button>
                      </Space>
                      {event.detection_verdict && (
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          Saved verdict: {event.detection_verdict}
                          {lsTaskUrl && (
                            <>
                              {" "}
                              <Button type="link" size="small" icon={<LinkOutlined />} href={lsTaskUrl} target="_blank">
                                Open task
                              </Button>
                            </>
                          )}
                        </Typography.Text>
                      )}
                    </>
                  )}

                  <Divider style={{ margin: "4px 0" }} />
                  <Typography.Text className="vp-inspector-kicker">
                    Staged {dirty ? `(${stagedBars.length || segments.length})` : ""}
                  </Typography.Text>
                  {dirty && (stagedBars.length > 0 || segments.length > 0) ? (
                    <List
                      size="small"
                      dataSource={
                        stagedBars.length > 0
                          ? stagedBars.map((b) => ({
                              key: b.id,
                              start_ms: b.start_ms,
                              end_ms: b.end_ms,
                              label: b.rowLabel,
                              side: b.side,
                            }))
                          : segments.map((s) => ({
                              key: s.segment_id,
                              start_ms: s.start_ms,
                              end_ms: s.end_ms,
                              label: humanLabel ?? "segment",
                              side: s.view,
                            }))
                      }
                      renderItem={(item) => (
                        <List.Item style={{ padding: "4px 0" }}>
                          <Typography.Text style={{ fontSize: 12 }}>
                            {fmtMs(item.start_ms)}–{fmtMs(item.end_ms)} · {item.label} ({item.side})
                          </Typography.Text>
                        </List.Item>
                      )}
                    />
                  ) : (
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      No unsaved bars
                    </Typography.Text>
                  )}

                  <Radio.Group
                    size="small"
                    value={humanLabel}
                    onChange={(e) => {
                      setHumanLabel(e.target.value);
                      setDirty(true);
                    }}
                  >
                    <Space direction="vertical">
                      {HUMAN_LABELS.map((l) => (
                        <Radio key={l} value={l}>
                          <Tag color={humanLabelColor(l)}>{l}</Tag>
                        </Radio>
                      ))}
                    </Space>
                  </Radio.Group>
                  {labelEncouragesSegments && segments.length === 0 && (
                    <Alert type="warning" showIcon message="True Arc needs timeline segments." />
                  )}
                  <Button
                    type="primary"
                    block
                    icon={<SaveOutlined />}
                    loading={saving}
                    disabled={!humanLabel}
                    onClick={() => handleSave(false)}
                  >
                    Save {dirty ? "•" : ""}
                  </Button>
                  <Button
                    block
                    icon={<StepForwardOutlined />}
                    loading={saving || advancing}
                    disabled={!humanLabel}
                    onClick={() => handleSave(true)}
                  >
                    Next ▸
                  </Button>

                  <Divider style={{ margin: "4px 0" }} />
                  <Typography.Text className="vp-inspector-kicker">Comments</Typography.Text>
                  <List
                    size="small"
                    dataSource={event.comments}
                    locale={{ emptyText: "—" }}
                    renderItem={(c) => (
                      <List.Item style={{ padding: "2px 0" }}>
                        <Typography.Text style={{ fontSize: 12 }}>
                          <strong>{c.author}</strong> — {c.text}
                        </Typography.Text>
                      </List.Item>
                    )}
                  />
                  <Space.Compact style={{ width: "100%" }}>
                    <Input
                      size="small"
                      value={commentText}
                      onChange={(e) => setCommentText(e.target.value)}
                      onPressEnter={handleComment}
                      placeholder="Comment"
                    />
                    <Button size="small" onClick={handleComment}>
                      Add
                    </Button>
                  </Space.Compact>
                </Space>
              )}
            </Card>
          </div>
        </Col>
      </Row>

      <Modal
        open={frameZoomOpen && !!inspFrame}
        onCancel={() => setFrameZoomOpen(false)}
        footer={null}
        width={720}
        title={
          inspFrame
            ? `${selectedBar?.side ?? ""} f${inspFrame.frame_index} — ${fmtMs(inspFrame.timestamp_ms)}`
            : "Detection frame"
        }
      >
        {inspFrame && (
          <Space direction="vertical" style={{ width: "100%" }} size={12}>
            <Image src={inspFrame.url} style={{ width: "100%" }} />
            <Space>
              <Button
                icon={<StepBackwardOutlined />}
                disabled={inspFrameIdx <= 0}
                onClick={() => setInspFrameIdx((i) => Math.max(0, i - 1))}
              >
                Prev frame
              </Button>
              <Button
                icon={<StepForwardOutlined />}
                disabled={inspFrameIdx >= inspSparkFrames.length - 1}
                onClick={() => setInspFrameIdx((i) => Math.min(inspSparkFrames.length - 1, i + 1))}
              >
                Next frame
              </Button>
            </Space>
          </Space>
        )}
      </Modal>

      <Modal open={clipInfoOpen} onCancel={() => setClipInfoOpen(false)} footer={null} title={`Event ${event.event_id}`}>
        <Descriptions column={1} size="small" bordered>
          <Descriptions.Item label="Context">{contextSectionTitle(event.context_label)}</Descriptions.Item>
          <Descriptions.Item label="Spark model">{sparkResult?.model_version || "—"}</Descriptions.Item>
          <Descriptions.Item label="AI label">{formatQueueAiLabel(event)}</Descriptions.Item>
          <Descriptions.Item label="Human label">{humanLabel ?? "—"}</Descriptions.Item>
          <Descriptions.Item label="Arc segments">{segments.length}</Descriptions.Item>
        </Descriptions>
      </Modal>

      <Modal
        open={vlmModalOpen}
        onCancel={() => setVlmModalOpen(false)}
        title="AI Validation"
        footer={[
          <Button key="close" type="primary" onClick={() => setVlmModalOpen(false)}>
            Close
          </Button>,
        ]}
      >
        {( ["left", "right"] as const).map((side) => {
          const s = event.model_prediction.sides?.[side];
          if (!s) return null;
          return (
            <Alert
              key={side}
              type={s.arc ? "success" : "info"}
              showIcon
              style={{ marginBottom: 8 }}
              message={`${side}: ${modelArcText(s.arc)}${s.evidence ? ` — ${s.evidence}` : ""}`}
            />
          );
        })}
      </Modal>
    </PageContainer>
  );
}
