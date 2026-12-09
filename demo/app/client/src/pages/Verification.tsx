import {
  ArrowLeftOutlined,
  DeleteOutlined,
  DownloadOutlined,
  ExperimentOutlined,
  ExportOutlined,
  PauseCircleFilled,
  PlayCircleFilled,
  RetweetOutlined,
  SaveOutlined,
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
  Input,
  InputNumber,
  List,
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
  runEventVlm,
  saveLabel,
  submitVerdict,
  saveSegments,
  type ArcSegment,
  type EquipmentAnnotatedFrame,
  type EquipmentDetectionBox,
  type EquipmentDetectionSegment,
  type EventView,
} from "../api";
import { ArcTimeline } from "../components/ArcTimeline";
import { DetectionTimeline } from "../components/DetectionTimeline";
import {
  HUMAN_LABELS,
  contextColor,
  contextSectionDescription,
  contextSectionTitle,
  contextOpmsFolder,
  fmtMs,
  humanLabelColor,
  modelArcText,
  modelLabelColor,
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

export function Verification() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { message } = App.useApp();
  const { dark } = useThemeMode();
  const { reviewer } = useReviewer();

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
        navigate("/queue");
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
      const updated = await submitVerdict(event.event_id, verdict, who);
      setEvent(updated);
      if (verdict === "correct") {
        message.success("Marked correct. It stays out of the retraining batch.");
      } else if (updated.retrain?.status === "sent") {
        message.success(
          "Marked incorrect. Sent to Label Studio, project Positive classes (10), and recorded for the next retraining batch.",
        );
      } else {
        message.success(
          "Marked incorrect. Recorded for the next retraining batch. Label Studio is not connected on this machine, so the task is waiting to be imported.",
        );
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
      content: "Running AI spark detection on each camera…",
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
          : `AI spark detection: ${updated.model_prediction.label}`,
        key: "vlm",
      });
    } catch (e) {
      message.error({
        content: `AI spark detection failed: ${(e as Error).message}`,
        key: "vlm",
      });
    } finally {
      setAnalyzing(false);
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

  const equipmentExportUrl = event
    ? `/api/events/${event.event_id}/equipment-detections/export`
    : "#";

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

  const arcDuration = segments.reduce((sum, s) => sum + Math.max(0, s.duration_ms), 0);
  const labelEncouragesSegments = humanLabel === "True Arc";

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
          <Button type="primary" onClick={() => navigate("/queue")}>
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

  return (
    <PageContainer
      header={{
        title: (
          <Space>
            <Button
              type="text"
              icon={<ArrowLeftOutlined />}
              onClick={() => navigate("/queue")}
            />
            <span>Event {event.event_id}</span>
            {event.verification_status === "verified" ? (
              <Badge
                status="success"
                text={event.reviewer ? `Verified by ${event.reviewer}` : "Verified"}
              />
            ) : (
              <Badge status="default" text="Unverified" />
            )}
          </Space>
        ),
        breadcrumb: {
          items: [{ title: "OACS" }, { title: "Verification" }, { title: event.event_id }],
        },
        extra: [
          <Button
            key="next"
            icon={<StepForwardOutlined />}
            loading={advancing}
            onClick={goNext}
          >
            Next unverified
          </Button>,
        ],
      }}
    >
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={16}>
          <Card size="small" styles={{ body: { padding: 12 } }}>
            <Row gutter={[12, 12]}>
              <Col span={12}>{videoPanel("left")}</Col>
              <Col span={12}>{videoPanel("right")}</Col>
            </Row>

            {/* transport */}
            <div
              style={{
                display: "flex",
                alignItems: "center",
                flexWrap: "wrap",
                gap: 12,
                margin: "12px 0 6px",
              }}
            >
              <Button
                type="primary"
                size="large"
                icon={playing ? <PauseCircleFilled /> : <PlayCircleFilled />}
                onClick={togglePlay}
              >
                {playing ? "Pause" : "Play both"}
              </Button>
              <Typography.Text strong style={{ fontVariantNumeric: "tabular-nums" }}>
                Active {activeSide}: {fmtMs(activeMs)} / {fmtMs(timelineDurationMs(activeSide))}
              </Typography.Text>
              {leftPlayable && rightPlayable && leftDurationMs > 0 && rightDurationMs > 0 && (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  Left {fmtMs(leftDurationMs)} · Right {fmtMs(rightDurationMs)}
                </Typography.Text>
              )}
              <Divider type="vertical" />
              <Space size={4}>
                <Tooltip title="Mark in (i / [)">
                  <Button size="small" onClick={() => markIn(activeSide)}>
                    Mark in {activeSide}
                  </Button>
                </Tooltip>
                <Tooltip title="Mark out (o / ])">
                  <Button size="small" onClick={() => commitOut(activeSide)}>
                    Mark out {activeSide}
                  </Button>
                </Tooltip>
                {activeInMark !== null && (
                  <Tag color="blue">
                    {activeSide} in @ {fmtMs(activeInMark)}
                  </Tag>
                )}
              </Space>
              <Divider type="vertical" />
              <Tooltip title="Loop the selected arc segment">
                <Button
                  size="small"
                  type={loop ? "primary" : "default"}
                  icon={<RetweetOutlined />}
                  onClick={() => setLoop((l) => !l)}
                >
                  Loop
                </Button>
              </Tooltip>
            </div>

            <Space direction="vertical" size={14} style={{ width: "100%", marginTop: 10 }}>
              {SIDES.map((side) => {
                const playable = isSidePlayable(side);
                const duration = timelineDurationMs(side);
                const selected = activeSide === side;
                return (
                  <div
                    key={side}
                    onClick={() => selectSide(side)}
                    style={{
                      border: `1px solid ${selected ? "#1677ff" : dark ? "#303030" : "#f0f0f0"}`,
                      borderRadius: 8,
                      padding: 10,
                    }}
                  >
                    <Space
                      size={8}
                      wrap
                      align="center"
                      style={{ width: "100%", marginBottom: 6 }}
                    >
                      <Tag color={side === "left" ? "cyan" : "purple"}>{side.toUpperCase()}</Tag>
                      {selected && <Tag color="blue">Active for marks</Tag>}
                      <Button
                        size="small"
                        icon={playingSides[side] ? <PauseCircleFilled /> : <PlayCircleFilled />}
                        disabled={!playable}
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleSidePlay(side);
                        }}
                      >
                        {playingSides[side] ? "Pause" : "Play side"}
                      </Button>
                      <Typography.Text strong style={{ fontVariantNumeric: "tabular-nums" }}>
                        {fmtMs(sideTimes[side])} / {fmtMs(duration)}
                      </Typography.Text>
                    </Space>
                    {playable ? (
                      <ArcTimeline
                        durationMs={duration}
                        currentMs={sideTimes[side]}
                        segments={segmentsForSide(side)}
                        eventId={event.event_id}
                        newSegmentView={side}
                        existingSegmentIds={segments.map((s) => s.segment_id)}
                        activeSegmentId={activeSegId}
                        brightness={brightness}
                        dark={dark}
                        onSeek={(ms) => {
                          selectSide(side);
                          seekSide(side, ms);
                        }}
                        onChange={(next) => updateSegmentsForSide(side, next)}
                        onSelectSegment={setActiveSegId}
                        onScrubStart={() => {
                          selectSide(side);
                          pauseSide(side);
                        }}
                      />
                    ) : (
                      <Typography.Text type="secondary">No playable {side} video.</Typography.Text>
                    )}
                  </div>
                );
              })}
            </Space>

            <Divider orientation="left" plain style={{ marginTop: 18 }}>
              Overhead line equipment timeline
            </Divider>
            <DetectionTimeline
              durationsMs={{
                left: timelineDurationMs("left"),
                right: timelineDurationMs("right"),
              }}
              currentMs={sideTimes}
              segments={normalizedDetectionSegments}
              dark={dark}
              onSeek={(side, ms) => {
                selectSide(side);
                seekSide(side, ms);
              }}
            />

            {annotatedDetectionFrames.length > 0 && (
              <>
                <Divider orientation="left" plain style={{ marginTop: 16 }}>
                  Saved detection frames
                </Divider>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  Exact decoded inference frames with boxes burned into the JPG, saved when the
                  OHL detector ran.
                </Typography.Text>
                <Row gutter={[12, 12]} style={{ marginTop: 8, maxHeight: 360, overflowY: "auto" }}>
                  {annotatedDetectionFrames.map((frame) => (
                    <Col xs={12} md={8} lg={6} key={`${frame.side}-${frame.frame_index}`}>
                      <button
                        type="button"
                        onClick={() => {
                          selectSide(frame.side);
                          seekSide(frame.side, timelineMsFromVideo(frame.side, frame.timestamp_ms));
                        }}
                        style={{
                          width: "100%",
                          padding: 0,
                          border: "1px solid #d9d9d9",
                          borderRadius: 8,
                          overflow: "hidden",
                          background: "transparent",
                          cursor: "pointer",
                          textAlign: "left",
                        }}
                      >
                        <img
                          src={mediaUrl(frame.image_path)}
                          alt={`${frame.side} detection frame ${frame.frame_index}`}
                          style={{ width: "100%", display: "block" }}
                        />
                        <div style={{ padding: "4px 6px" }}>
                          <Space size={4} wrap>
                            <Tag color={frame.side === "left" ? "cyan" : "purple"}>
                              {frame.side}
                            </Tag>
                            <Typography.Text style={{ fontSize: 12 }}>
                              {fmtMs(frame.timestamp_ms)}
                            </Typography.Text>
                            <Typography.Text type="secondary" style={{ fontSize: 11 }}>
                              {frame.box_count} section · {frame.neutral_box_count ?? 0} neutral
                            </Typography.Text>
                          </Space>
                        </div>
                      </button>
                    </Col>
                  ))}
                </Row>
              </>
            )}

            <Alert
              style={{ marginTop: 18 }}
              type="info"
              showIcon
              message="Left and right have separate scrub timelines. Equipment overlays follow video playback for review, while saved detection frames are exact inference-frame JPGs with boxes burned in."
            />

            {/* JPG key-frame quick reference */}
            <Divider orientation="left" plain style={{ marginTop: 16 }}>
              Key-frame thumbnails
            </Divider>
            <Row gutter={12}>
              {(["left", "right"] as const).map((side) => {
                const jpg = side === "left" ? event.left_jpg : event.right_jpg;
                const asset = side === "left" ? event.assets.left_jpg : event.assets.right_jpg;
                return (
                  <Col span={12} key={side}>
                    {asset.exists && !asset.is_zero_byte ? (
                      <img
                        src={mediaUrl(jpg)}
                        alt={`${side} key frame`}
                        style={{ width: "100%", borderRadius: 8, display: "block" }}
                      />
                    ) : (
                      <div
                        style={{
                          aspectRatio: "16/9",
                          background: dark ? "#1f1f1f" : "#f5f5f5",
                          borderRadius: 8,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                        }}
                      >
                        <Tag>No {side} key frame</Tag>
                      </div>
                    )}
                  </Col>
                );
              })}
            </Row>
          </Card>
        </Col>

        {/* sidebar */}
        <Col xs={24} lg={8}>
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            {/* model prediction (clearly separated) */}
            <Card
              size="small"
              title={
                <Space>
                  <ThunderboltFilled style={{ color: "#fa8c16" }} />
                  AI spark detection
                </Space>
              }
              extra={
                event.model_prediction.arc !== null && (
                  <Button
                    size="small"
                    type="text"
                    icon={<ExperimentOutlined />}
                    loading={analyzing}
                    onClick={handleRunVlm}
                  >
                    Re-run
                  </Button>
                )
              }
            >
              {event.model_prediction.arc === null &&
              !event.model_prediction.sides?.left &&
              !event.model_prediction.sides?.right ? (
                <Space direction="vertical" style={{ width: "100%" }}>
                  <Typography.Text type="secondary">
                    Not analyzed yet. Run AI spark detection on both camera views.
                    The AI engine stays loaded so later runs are fast.
                  </Typography.Text>
                  <Button
                    type="primary"
                    icon={<ExperimentOutlined />}
                    loading={analyzing}
                    onClick={handleRunVlm}
                    block
                  >
                    Run AI spark detection
                  </Button>
                </Space>
              ) : (
                <Space direction="vertical" style={{ width: "100%" }}>
                  {event.model_prediction.sides?.left || event.model_prediction.sides?.right ? (
                    (["left", "right"] as const).map((side) => {
                      const s = event.model_prediction.sides?.[side];
                      const playable =
                        side === "left" ? leftPlayable : rightPlayable;
                      if (!s && !playable) return null;
                      return (
                        <div
                          key={side}
                          style={{
                            padding: "8px 10px",
                            borderRadius: 6,
                            background: dark ? "rgba(255,255,255,0.04)" : "rgba(0,0,0,0.02)",
                          }}
                        >
                          <Space wrap align="center" style={{ marginBottom: 4 }}>
                            <Typography.Text strong style={{ textTransform: "capitalize" }}>
                              {side} camera
                            </Typography.Text>
                            {s ? (
                              <>
                                <Tag
                                  color={
                                    s.review === "weak_positive"
                                      ? "gold"
                                      : modelLabelColor(
                                          s.arc ? "Arc" : s.arc === false ? "No Arc" : "Not analyzed",
                                        )
                                  }
                                >
                                  {modelArcText(s.arc)}
                                </Tag>
                                {s.review === "weak_positive" && (
                                  <Tag color="gold" style={{ margin: 0 }}>
                                    Needs review
                                  </Tag>
                                )}
                                {s.review === "strong_positive" && (
                                  <Tag color="red" style={{ margin: 0 }}>
                                    Isolated flash
                                  </Tag>
                                )}
                                {typeof s.confidence === "number" && (
                                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                                    {Math.round(s.confidence * 100)}% conf.
                                  </Typography.Text>
                                )}
                              </>
                            ) : (
                              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                                Not analyzed
                              </Typography.Text>
                            )}
                          </Space>
                          {s?.when && (
                            <Typography.Text style={{ fontSize: 12, display: "block" }}>
                              <strong>When:</strong> {s.when}
                            </Typography.Text>
                          )}
                          {s?.evidence && (
                            <Typography.Text
                              type="secondary"
                              style={{ fontSize: 12, display: "block" }}
                            >
                              {s.evidence}
                            </Typography.Text>
                          )}
                          {s?.signal && (
                            <Typography.Text
                              type="secondary"
                              style={{ fontSize: 11, display: "block", marginTop: 4 }}
                            >
                              Peak {s.signal.peak_hot_pct.toFixed(3)}% at{" "}
                              {s.signal.peak_time?.toFixed(2) ?? "—"}s · isolation{" "}
                              {s.signal.isolation_ratio.toFixed(1)}x
                            </Typography.Text>
                          )}
                        </div>
                      );
                    })
                  ) : (
                    <Space wrap align="center">
                      <Typography.Text type="secondary">Arc detected:</Typography.Text>
                      <Tag color={modelLabelColor(event.model_prediction.label)}>
                        {modelArcText(event.model_prediction.arc)}
                      </Tag>
                      <Statistic
                        valueStyle={{ fontSize: 16 }}
                        value={event.model_prediction.confidence * 100}
                        precision={0}
                        suffix="% conf."
                      />
                    </Space>
                  )}
                  {event.model_prediction.sides?.left || event.model_prediction.sides?.right ? (
                    <Typography.Text type="secondary" style={{ fontSize: 11 }}>
                      Event summary:{" "}
                      <Tag
                        color={modelLabelColor(event.model_prediction.label)}
                        style={{ fontSize: 11, margin: 0 }}
                      >
                        {modelArcText(event.model_prediction.arc)}
                      </Tag>
                      {event.model_prediction.arc !== null && (
                        <> · arc if either camera reports one</>
                      )}
                    </Typography.Text>
                  ) : (
                    <>
                      {event.model_prediction.when && (
                        <Typography.Text style={{ fontSize: 12 }}>
                          <strong>When:</strong> {event.model_prediction.when}
                        </Typography.Text>
                      )}
                      {event.model_prediction.evidence && (
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          {event.model_prediction.evidence}
                        </Typography.Text>
                      )}
                    </>
                  )}
                </Space>
              )}
            </Card>

            <Card
              size="small"
              title="Overhead line equipment detection"
              extra={
                event.equipment_detection.status === "analyzed" && (
                  <Button
                    size="small"
                    type="text"
                    icon={<ExperimentOutlined />}
                    loading={detectingEquipment}
                    onClick={handleRunEquipmentDetection}
                  >
                    Re-run
                  </Button>
                )
              }
            >
              {event.equipment_detection.status === "not_analyzed" ? (
                <Space direction="vertical" style={{ width: "100%" }}>
                  <Typography.Text type="secondary">
                    Run the section-insulator YOLO detector on the uploaded left/right clips.
                    Detections are smoothed over time so short flicker gaps do not fragment the
                    timeline.
                  </Typography.Text>
                  <Space direction="vertical" size={4} style={{ width: "100%" }}>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      Confidence threshold
                    </Typography.Text>
                    <InputNumber
                      min={1}
                      max={99}
                      step={5}
                      value={Math.round(equipmentConfThreshold * 100)}
                      formatter={(value) => `${value}%`}
                      parser={(value) => Number(value?.replace("%", "") ?? 35)}
                      onChange={(value) => {
                        if (typeof value === "number" && Number.isFinite(value)) {
                          setEquipmentConfThreshold(clampEquipmentConfThreshold(value / 100));
                        }
                      }}
                      style={{ width: "100%" }}
                    />
                  </Space>
                  <Button
                    type="primary"
                    icon={<ExperimentOutlined />}
                    loading={detectingEquipment}
                    onClick={handleRunEquipmentDetection}
                    block
                  >
                    Analyze OHL equipment
                  </Button>
                </Space>
              ) : event.equipment_detection.status === "error" ? (
                <Alert
                  type="error"
                  showIcon
                  message="Equipment detection failed"
                  description={event.equipment_detection.error}
                />
              ) : (
                <Space direction="vertical" style={{ width: "100%" }}>
                  <Space wrap>
                    <Tag color={event.equipment_detection.summary.detected ? "green" : "default"}>
                      {event.equipment_detection.summary.detected ? "Detected" : "No detection"}
                    </Tag>
                    <Statistic
                      valueStyle={{ fontSize: 16 }}
                      value={detectionSegments.length}
                      suffix="segment(s)"
                    />
                    <Statistic
                      valueStyle={{ fontSize: 16 }}
                      value={
                        Math.max(
                          event.equipment_detection.summary.max_confidence,
                          event.equipment_detection.summary.max_neutral_confidence ?? 0,
                        ) * 100
                      }
                      precision={0}
                      suffix="% max"
                    />
                    <Statistic
                      valueStyle={{ fontSize: 16 }}
                      value={neutralSectionSegmentCount}
                      suffix="neutral section segment(s)"
                    />
                    <Statistic
                      valueStyle={{ fontSize: 16 }}
                      value={event.equipment_detection.summary.annotated_frame_count ?? 0}
                      suffix="saved frame(s)"
                    />
                    <Tag>Threshold {(detectionThreshold * 100).toFixed(0)}%</Tag>
                  </Space>
                  <Space direction="vertical" size={4} style={{ width: "100%" }}>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      Re-run confidence threshold
                    </Typography.Text>
                    <InputNumber
                      min={1}
                      max={99}
                      step={5}
                      value={Math.round(equipmentConfThreshold * 100)}
                      formatter={(value) => `${value}%`}
                      parser={(value) => Number(value?.replace("%", "") ?? 35)}
                      onChange={(value) => {
                        if (typeof value === "number" && Number.isFinite(value)) {
                          setEquipmentConfThreshold(clampEquipmentConfThreshold(value / 100));
                        }
                      }}
                      style={{ width: "100%" }}
                    />
                  </Space>
                  {detectionSegments.length > 0 ? (
                    <List
                      size="small"
                      dataSource={detectionSegments}
                      renderItem={(seg) => (
                        <List.Item
                          onClick={() => {
                            selectSide(seg.side);
                            seekSide(
                              seg.side,
                              timelineMsFromVideo(seg.side, seg.start_ms),
                            );
                          }}
                          style={{ cursor: "pointer" }}
                        >
                          <Space direction="vertical" size={0}>
                            <Space>
                              <Tag color={seg.side === "left" ? "cyan" : "purple"}>
                                {seg.side}
                              </Tag>
                              <Typography.Text strong>{seg.class_name}</Typography.Text>
                              <Typography.Text type="secondary">
                                {(seg.max_confidence * 100).toFixed(0)}%
                              </Typography.Text>
                            </Space>
                            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                              {fmtMs(seg.start_ms)} - {fmtMs(seg.end_ms)} · {seg.box_count} box(es)
                            </Typography.Text>
                          </Space>
                        </List.Item>
                      )}
                    />
                  ) : (
                    <Typography.Text type="secondary">No smoothed detection ranges.</Typography.Text>
                  )}
                  <Button
                    icon={<DownloadOutlined />}
                    href={equipmentExportUrl}
                    target="_blank"
                    block
                  >
                    Download bounding boxes JSON
                  </Button>
                  <Typography.Text type="secondary" style={{ fontSize: 11 }}>
                    {event.equipment_detection.model_version} · boxes are model predictions.
                  </Typography.Text>
                </Space>
              )}
            </Card>

            {/* human verification */}
            <Card size="small" title="Is this detection correct?">
              <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginBottom: 8 }}>
                If the detection is incorrect, the alarm is sent to Label Studio for you to flag, and it is recorded for the next retraining batch.
              </Typography.Paragraph>
              <Space style={{ width: "100%" }} direction="vertical">
                <Button
                  type="primary"
                  block
                  loading={saving}
                  onClick={() => handleVerdict("correct")}
                >
                  Detection is correct
                </Button>
                <Button danger block loading={saving} onClick={() => handleVerdict("incorrect")}>
                  Detection is incorrect
                </Button>
                <Button
                  icon={<ExportOutlined />}
                  href="http://192.168.50.214:8081/projects/4/data"
                  target="_blank"
                  rel="noreferrer"
                  block
                >
                  Label Studio
                </Button>
              </Space>
            </Card>

            <Card size="small" title="Human verification">
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                Is this a real arc? (required)
              </Typography.Text>
              <Radio.Group
                style={{ display: "block", marginTop: 8 }}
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
                <Alert
                  style={{ marginTop: 12 }}
                  type="warning"
                  showIcon
                  message="Mark at least one arc segment for a True Arc label."
                />
              )}

              <Button
                type="primary"
                icon={<StepForwardOutlined />}
                block
                style={{ marginTop: 16 }}
                loading={saving}
                onClick={() => handleSave(true)}
                disabled={!humanLabel}
              >
                Save & next {dirty ? "•" : ""}
              </Button>
              <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                <Button
                  icon={<SaveOutlined />}
                  loading={saving}
                  onClick={() => handleSave(false)}
                  disabled={!humanLabel}
                  style={{ flex: 1 }}
                >
                  Save
                </Button>
                <Tooltip title="Go to next unverified event without saving">
                  <Button
                    icon={<StepForwardOutlined />}
                    loading={advancing}
                    onClick={goNext}
                    style={{ flex: 1 }}
                  >
                    Skip
                  </Button>
                </Tooltip>
              </div>
            </Card>

            {/* segments list */}
            <Card
              size="small"
              title={`Arc segments (${segments.length})`}
              extra={
                <Typography.Text type="secondary">
                  Total {fmtMs(arcDuration)}
                </Typography.Text>
              }
            >
              {segments.length === 0 ? (
                <Empty
                  image={Empty.PRESENTED_IMAGE_SIMPLE}
                  description="No arc segments. Drag on the timeline or use Mark in/out."
                />
              ) : (
                <List
                  size="small"
                  dataSource={segments.filter((s) => s.duration_ms >= 60)}
                  renderItem={(s) => (
                    <List.Item
                      style={{
                        cursor: "pointer",
                        background:
                          s.segment_id === activeSegId
                            ? dark
                              ? "#111d2c"
                              : "#e6f4ff"
                            : undefined,
                        borderRadius: 6,
                        padding: 8,
                      }}
                      onClick={() => jumpToSegment(s)}
                      actions={[
                        <Button
                          key="del"
                          type="text"
                          danger
                          size="small"
                          icon={<DeleteOutlined />}
                          onClick={(e) => {
                            e.stopPropagation();
                            deleteSegment(s.segment_id);
                          }}
                        />,
                      ]}
                    >
                      <Space direction="vertical" size={2}>
                        <Typography.Text strong>
                          {fmtMs(s.start_ms)} → {fmtMs(s.end_ms)}{" "}
                          <Typography.Text type="secondary">
                            ({s.duration_ms} ms)
                          </Typography.Text>
                        </Typography.Text>
                        <Segmented
                          size="small"
                          value={s.view}
                          onChange={(v) => setSegView(s.segment_id, v as ArcSegment["view"])}
                          options={[
                            { label: "Both", value: "both" },
                            { label: "Left", value: "left" },
                            { label: "Right", value: "right" },
                          ]}
                        />
                      </Space>
                    </List.Item>
                  )}
                />
              )}
            </Card>

            {/* metadata */}
            <Card size="small" title="Event metadata & context">
              <div style={{ marginBottom: 12 }}>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  Track section
                </Typography.Text>
                <div style={{ marginTop: 6 }}>
                  <Tag
                    color={contextColor(event.context_label)}
                    style={{ fontSize: 13, padding: "2px 10px", marginInlineEnd: 0 }}
                  >
                    {contextSectionTitle(event.context_label)}
                  </Tag>
                </div>
                {contextSectionDescription(event.context_label) && (
                  <Typography.Paragraph
                    type="secondary"
                    style={{ fontSize: 12, margin: "8px 0 0" }}
                  >
                    {contextSectionDescription(event.context_label)}
                  </Typography.Paragraph>
                )}
              </div>
              <Descriptions column={1} size="small">
                <Descriptions.Item label="Event ID">{event.event_id}</Descriptions.Item>
                <Descriptions.Item label="Date">
                  {event.event_date ?? "—"}
                </Descriptions.Item>
                <Descriptions.Item label="OPMS folder">
                  {contextOpmsFolder(event.context_label)}
                </Descriptions.Item>
                {event.line && (
                  <Descriptions.Item label="Line">{event.line}</Descriptions.Item>
                )}
                {event.environment && (
                  <Descriptions.Item label="Environment">
                    {event.environment}
                  </Descriptions.Item>
                )}
                <Descriptions.Item label="Source group">
                  {event.source_group}
                </Descriptions.Item>
                <Descriptions.Item label="Source path">
                  <Typography.Text style={{ fontSize: 12 }} copyable>
                    {event.source_path}
                  </Typography.Text>
                </Descriptions.Item>
                <Descriptions.Item label="Overlay arc duration">
                  {event.metadata.overlay_arc_duration_ms
                    ? `${event.metadata.overlay_arc_duration_ms} ms`
                    : "— (OCR pending)"}
                </Descriptions.Item>
              </Descriptions>
            </Card>

            {/* comments */}
            <Card size="small" title={`Comments (${event.comments.length})`}>
              {event.comments.length > 0 && (
                <List
                  size="small"
                  dataSource={event.comments}
                  style={{ marginBottom: 8 }}
                  renderItem={(c) => (
                    <List.Item>
                      <Space direction="vertical" size={0}>
                        <Typography.Text strong style={{ fontSize: 12 }}>
                          {c.author}{" "}
                          <Typography.Text type="secondary" style={{ fontWeight: 400 }}>
                            {new Date(c.created_at).toLocaleString()}
                          </Typography.Text>
                        </Typography.Text>
                        <Typography.Text>{c.text}</Typography.Text>
                      </Space>
                    </List.Item>
                  )}
                />
              )}
              <Space.Compact style={{ width: "100%" }}>
                <Input
                  placeholder="Add a review comment"
                  value={commentText}
                  onChange={(e) => setCommentText(e.target.value)}
                  onPressEnter={handleComment}
                />
                <Button onClick={handleComment}>Add</Button>
              </Space.Compact>
            </Card>
          </Space>
        </Col>
      </Row>
    </PageContainer>
  );
}
