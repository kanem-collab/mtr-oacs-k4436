import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { App } from "antd";
import {
  addComment,
  fetchAlarm,
  fetchEvent,
  fetchEvents,
  fetchNextUnverified,
  runEventSparkDetection,
  runEventVlm,
  submitVerdict,
  verdictSuccessMessage,
  type AlarmDetail,
  type EventView,
} from "../../api";
import { formatQueueAiLabel, modelArcText, sparkDetectionFor } from "../../constants";
import { useThemeMode } from "../../main";
import { useLabelStudioProjects } from "../../hooks/useLabelStudioProjects";
import { useCallbackRef } from "../useCallbackRef";
import {
  CLASSES,
  apiSide,
  cls,
  mapEventToDetections,
  newDetId,
  type ApiSide,
  type Det,
  type UiSide as Side,
} from "./mapEventToDetections";
import { eventFromAlarm, isAlarmId } from "./opmsEvent";
import { buildInspFrameEntries } from "./inspFrameEntries";
import { useInspectorVideoPreview } from "./useInspectorVideoPreview";
import { demoPrimaryView, playbackMp4ForSide } from "./playbackVideo";
import { frameAtTimeline, stepAvailableFrameTimeline, nearestAvailableFrameIndex } from "./availableVideoFrames";
import { seekMsForDetection } from "./detectionGanttBounds";
import { stepTimelineMs } from "./stepTimeline";
import { MIN_SEGMENT_FRAME_MS } from "./videoFrame";
import type { LaneFilter } from "./verificationConstants";
import { ZERO_SIDE_PLAYING, ZERO_SIDE_TIMES } from "./verificationConstants";

const FRAME_MS = MIN_SEGMENT_FRAME_MS;

const mkStaged = (
  o: Pick<Det, "classId" | "side" | "start" | "end"> & Partial<Det>,
): Det => ({
  id: newDetId(),
  kind: "staged",
  verdict: null,
  lsTaskId: null,
  pendingSync: false,
  vlm: null,
  annotated: false,
  ...o,
});

export function useVerificationPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { dark } = useThemeMode();
  const { message, modal } = App.useApp();
  const labelStudio = useLabelStudioProjects();

  const [event, setEvent] = useState<EventView | null>(null);
  /** The alarm, when it comes from the database and not from the demo store. */
  const [dbAlarm, setDbAlarm] = useState<AlarmDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  /** Numbers each load, so that only the latest one's answer is used. */
  const loadSeq = useRef(0);
  const [saving, setSaving] = useState(false);
  const [advancing, setAdvancing] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [detectingSpark, setDetectingSpark] = useState(false);
  const [commentText, setCommentText] = useState("");

  const [sideTime, setSideTime] = useState<Record<Side, number>>({ ...ZERO_SIDE_TIMES });
  const [sidePlaying, setSidePlayingState] = useState<Record<Side, boolean>>({
    ...ZERO_SIDE_PLAYING,
  });
  const [loop, setLoop] = useState(false);
  const [activeSide, setActiveSide] = useState<Side>("L");
  const [view, setView] = useState<LaneFilter>("both");
  const [selection, setSelection] = useState<{ start: number; end: number; side: Side } | null>(null);
  const [pickedClass, setPickedClass] = useState("excessive");
  const [detections, setDetections] = useState<Det[]>([]);
  const [staged, setStaged] = useState<Det[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [mediaErrors, setMediaErrors] = useState<Record<Side, string | null>>({ L: null, R: null });
  const [leftDurationMs, setLeftDurationMs] = useState(0);
  const [rightDurationMs, setRightDurationMs] = useState(0);
  const [mediaStartOffsets, setMediaStartOffsets] = useState<Record<ApiSide, number>>({
    left: 0,
    right: 0,
  });
  const [playableEndMs, setPlayableEndMs] = useState<Record<ApiSide, number>>({ left: 0, right: 0 });

  const leftRef = useRef<HTMLVideoElement>(null);
  const rightRef = useRef<HTMLVideoElement>(null);
  const rafRef = useRef(0);
  const activeSideRef = useRef<Side>("L");
  const sideTimesRef = useRef<Record<Side, number>>({ ...ZERO_SIDE_TIMES });
  const playingSidesRef = useRef<Record<Side, boolean>>({ ...ZERO_SIDE_PLAYING });
  const leftDur = useRef(0);
  const rightDur = useRef(0);
  const mediaInitRef = useRef<Record<ApiSide, boolean>>({ left: false, right: false });
  const mediaStartOffsetRef = useRef<Record<ApiSide, number>>({ left: 0, right: 0 });
  const playableEndRef = useRef<Record<ApiSide, number>>({ left: 0, right: 0 });
  const playBothInFlightRef = useRef(false);
  /** How often each video was loaded again by itself after an error. */
  const videoRetriesRef = useRef<Record<Side, number>>({ L: 0, R: 0 });
  const [clipOpen, setClipOpen] = useState(false);
  const [vlmOpen, setVlmOpen] = useState(false);

  const videoForSide = (side: ApiSide) => (side === "left" ? leftRef.current : rightRef.current);
  const uiToApi = (side: Side): ApiSide => apiSide(side);
  const sideDurMs = (side: Side) => (side === "L" ? leftDur.current : rightDur.current);
  const sideMediaOffset = (side: Side) => mediaStartOffsetRef.current[uiToApi(side)];
  const sidePlayableEndMs = (side: Side) => {
    const api = uiToApi(side);
    const cached = playableEndRef.current[api];
    if (cached > 0) return cached;
    const el = videoForSide(api);
    if (el && el.seekable.length > 0) return el.seekable.end(el.seekable.length - 1) * 1000;
    return sideDurMs(side);
  };
  const timelineDurationMs = (side: Side) =>
    Math.max(1, sidePlayableEndMs(side) - sideMediaOffset(side));
  const ganttDurMs = Math.max(timelineDurationMs("L"), timelineDurationMs("R"), 1);

  const isSidePlayable = (side: Side) => {
    if (!event) return false;
    if (!playbackMp4ForSide(event, side)) return false;
    const api = apiSide(side);
    const playPath = playbackMp4ForSide(event, side);
    const raw = api === "left" ? event.left_mp4 : event.right_mp4;
    if (playPath === raw) {
      const asset = api === "left" ? event.assets.left_mp4 : event.assets.right_mp4;
      return asset.exists && !asset.is_zero_byte;
    }
    return true;
  };

  const videoMsFromTimeline = (side: Side, timelineMs: number) => timelineMs + sideMediaOffset(side);
  const timelineMsFromVideo = (side: Side, videoMs: number) =>
    Math.max(0, videoMs - sideMediaOffset(side));

  const setSidePlaying = (side: Side, next: boolean) => {
    playingSidesRef.current = { ...playingSidesRef.current, [side]: next };
    setSidePlayingState((prev) => (prev[side] === next ? prev : { ...prev, [side]: next }));
  };

  const applySideTime = (side: Side, timelineMs: number) => {
    const dur = timelineDurationMs(side);
    const clamped = Math.max(0, Math.min(dur, timelineMs));
    sideTimesRef.current = { ...sideTimesRef.current, [side]: clamped };
    setSideTime((prev) => (Math.abs(prev[side] - clamped) < 0.5 ? prev : { ...prev, [side]: clamped }));
  };

  const refreshPlayableExtents = (api: ApiSide) => {
    const el = videoForSide(api);
    if (!el || !Number.isFinite(el.duration) || el.duration <= 0) return;
    let endMs = el.duration * 1000;
    if (el.seekable.length > 0) endMs = el.seekable.end(el.seekable.length - 1) * 1000;
    if (Math.abs(playableEndRef.current[api] - endMs) < 1) return;
    playableEndRef.current[api] = endMs;
    setPlayableEndMs((s) => ({ ...s, [api]: endMs }));
  };

  const initMediaTimeline = (api: ApiSide) => {
    const el = videoForSide(api);
    const ui: Side = api === "left" ? "L" : "R";
    if (!el || mediaInitRef.current[api]) return;
    if (playingSidesRef.current.L || playingSidesRef.current.R) return;
    mediaInitRef.current[api] = true;
    void new Promise<number>((resolve) => {
      el.pause();
      let settled = false;
      const finish = () => {
        if (settled) return;
        settled = true;
        el.removeEventListener("seeked", onSeeked);
        const seekableStartMs = el.seekable.length > 0 ? el.seekable.start(0) * 1000 : 0;
        resolve(Math.max(seekableStartMs, el.currentTime * 1000));
      };
      const onSeeked = () => requestAnimationFrame(() => requestAnimationFrame(finish));
      el.addEventListener("seeked", onSeeked);
      try {
        el.currentTime = 0;
      } catch {
        finish();
      }
    }).then((offsetMs) => {
      mediaStartOffsetRef.current[api] = offsetMs;
      setMediaStartOffsets((prev) => ({ ...prev, [api]: offsetMs }));
      try {
        el.currentTime = offsetMs / 1000;
      } catch {}
      refreshPlayableExtents(api);
      applySideTime(ui, 0);
      setSidePlaying(ui, false);
      if (event) {
        setDetections(mapEventToDetections(event, mediaStartOffsetRef.current));
        setStaged([]);
      }
    });
  };

  const loadEvent = useCallback(
    (eventId: string) => {
      const seq = ++loadSeq.current;
      setLoading(true);
      setLoadFailed(false);
      const found = isAlarmId(eventId) ? fetchAlarm(eventId) : null;
      (found ? found.then(eventFromAlarm) : fetchEvent(eventId))
        .then(async (ev) => {
          const alarm = await found;
          if (seq !== loadSeq.current) return;
          setDbAlarm(alarm);
          setEvent(ev);
          const primary = demoPrimaryView(ev);
          const primaryUi: Side = primary === "right" ? "R" : "L";
          setDetections(mapEventToDetections(ev, { left: 0, right: 0 }));
          setStaged([]);
          setSelection(null);
          setSelectedId(null);
          const leftOk =
            !!playbackMp4ForSide(ev, "L") ||
            (ev.assets.left_mp4.exists && !ev.assets.left_mp4.is_zero_byte);
          const rightOk =
            !!playbackMp4ForSide(ev, "R") ||
            (ev.assets.right_mp4.exists && !ev.assets.right_mp4.is_zero_byte);
          setView(leftOk && rightOk ? "both" : leftOk ? "L" : rightOk ? "R" : primary ? primaryUi : "both");
          sideTimesRef.current = { ...ZERO_SIDE_TIMES };
          playingSidesRef.current = { ...ZERO_SIDE_PLAYING };
          setSideTime({ ...ZERO_SIDE_TIMES });
          setSidePlayingState({ ...ZERO_SIDE_PLAYING });
          setMediaErrors({ L: null, R: null });
          videoRetriesRef.current = { L: 0, R: 0 };
          leftDur.current = 0;
          rightDur.current = 0;
          setLeftDurationMs(0);
          setRightDurationMs(0);
          mediaInitRef.current = { left: false, right: false };
          mediaStartOffsetRef.current = { left: 0, right: 0 };
          playableEndRef.current = { left: 0, right: 0 };
          setMediaStartOffsets({ left: 0, right: 0 });
          setPlayableEndMs({ left: 0, right: 0 });
        })
        .catch(() => {
          if (seq !== loadSeq.current) return;
          // Nothing of the alarm before may stay, or it could be judged under this one's address.
          setEvent(null);
          setDbAlarm(null);
          setDetections([]);
          setStaged([]);
          setSelection(null);
          setSelectedId(null);
          setLoadFailed(true);
        })
        .finally(() => {
          if (seq === loadSeq.current) setLoading(false);
        });
    },
    [],
  );

  useEffect(() => {
    if (id) loadEvent(id);
    else {
      loadSeq.current++;
      setLoadFailed(false);
      fetchEvents({ status: "unverified", completeness: "complete", pageSize: 1 }).then((res) => {
        if (res.items[0]) navigate(`/verify/${res.items[0].event_id}`, { replace: true });
        else setLoading(false);
      });
    }
  }, [id, loadEvent, navigate]);

  const seekSideTo = useCallbackRef((side: Side, timelineMs: number): Promise<number> => {
    const api = uiToApi(side);
    const el = videoForSide(api);
    const dur = timelineDurationMs(side);
    const clamped = Math.max(0, Math.min(dur, timelineMs));
    if (!el || !isSidePlayable(side) || sideDurMs(side) <= 0) {
      applySideTime(side, clamped);
      return Promise.resolve(clamped);
    }
    const targetSec = Math.min(
      videoMsFromTimeline(side, clamped) / 1000,
      Math.max(sideMediaOffset(side) / 1000, sidePlayableEndMs(side) / 1000 - 0.001),
    );
    applySideTime(side, clamped);
    if (Math.abs(el.currentTime - targetSec) < 0.02) {
      return Promise.resolve(timelineMsFromVideo(side, el.currentTime * 1000));
    }
    return new Promise((resolve) => {
      let settled = false;
      const finish = () => {
        if (settled) return;
        settled = true;
        el.removeEventListener("seeked", onSeeked);
        const pos = timelineMsFromVideo(side, el.currentTime * 1000);
        applySideTime(side, pos);
        resolve(pos);
      };
      const onSeeked = () => finish();
      el.addEventListener("seeked", onSeeked);
      try {
        el.currentTime = targetSec;
      } catch {
        finish();
      }
    });
  });

  const seekSide = useCallbackRef((side: Side, timelineMs: number) => {
    void seekSideTo(side, timelineMs);
  });

  const pauseSide = useCallbackRef((side: Side) => {
    videoForSide(uiToApi(side))?.pause();
    setSidePlaying(side, false);
  });

  const pausePlayback = useCallbackRef(() => {
    for (const side of ["L", "R"] as const) {
      videoForSide(uiToApi(side))?.pause();
      setSidePlaying(side, false);
    }
  });

  const playSide = useCallbackRef((side: Side, fromTimelineMs?: number): Promise<void> => {
    const api = uiToApi(side);
    const el = videoForSide(api);
    const dur = timelineDurationMs(side);
    if (!el || !isSidePlayable(side) || dur <= 0) return Promise.resolve();
    const requested = fromTimelineMs ?? sideTimesRef.current[side];
    const atEnd = el.ended || requested >= dur - 40;
    const startMs = atEnd ? 0 : Math.max(0, Math.min(dur - 1, requested));
    return (async () => {
      el.pause();
      setSidePlaying(side, false);
      await seekSideTo(side, startMs);
      try {
        await el.play();
        setSidePlaying(side, true);
      } catch {
        setSidePlaying(side, false);
      }
    })();
  });

  const playBoth = useCallbackRef(() => {
    if (playBothInFlightRef.current) return;
    const sides = (["L", "R"] as const).filter((s) => isSidePlayable(s) && timelineDurationMs(s) > 0);
    if (!sides.length) return;
    void (async () => {
      playBothInFlightRef.current = true;
      try {
        const startMs = sideTimesRef.current[activeSideRef.current];
        await Promise.all(sides.map((s) => playSide(s, startMs)));
      } finally {
        playBothInFlightRef.current = false;
      }
    })();
  });

  const togglePlay = useCallback(() => {
    if (playingSidesRef.current.L || playingSidesRef.current.R) pausePlayback();
    else playBoth();
  }, []);

  const sparkResult = event ? sparkDetectionFor(event) : null;
  const vlmRun = !!event && (["left", "right"] as const).some((s) => {
    const arc = event.model_prediction.sides?.[s]?.arc;
    return arc !== null && arc !== undefined;
  });

  const all = useMemo(() => [...detections, ...staged], [detections, staged]);
  const selected = useMemo(() => all.find((d) => d.id === selectedId) ?? null, [all, selectedId]);
  const aiDets = useMemo(() => detections.filter((d) => d.kind === "ai"), [detections]);
  const eventVerified =
    aiDets.length > 0 && aiDets.every((d) => d.verdict) && staged.length === 0;
  const lsJobs = useMemo(
    () => detections.filter((d) => d.lsTaskId || d.pendingSync || d.verdict === "incorrect"),
    [detections],
  );
  const visibleSides: Side[] = view === "both" ? ["L", "R"] : [view];
  const anyPlaying = sidePlaying.L || sidePlaying.R;

  const inspectorAiSide = selected?.kind === "ai" ? selected.side : null;
  const inspectorTimelineMs = inspectorAiSide ? sideTime[inspectorAiSide] : 0;

  const detFrameSamples = useCallback(
    (d: Det) => {
      if (!event) return [];
      return buildInspFrameEntries(d, event, mediaStartOffsets)
        .sort((a, b) => a.ts - b.ts || a.f - b.f)
        .map((e) => ({ timelineMs: e.ts, frameIndex: e.f, videoMs: e.videoMs }));
    },
    [event, mediaStartOffsets],
  );

  const inspectorSegmentFrames = useMemo(() => {
    if (!selected || selected.kind !== "ai") return [];
    return detFrameSamples(selected);
  }, [selected, detFrameSamples]);

  const inspNearest = selected?.kind === "ai"
    ? frameAtTimeline(inspectorSegmentFrames, sideTime[selected.side])
    : null;
  const inspSegmentLo = selected?.start ?? 0;
  const inspSegmentHi = selected?.end ?? 0;
  const inspPlayheadSnapped = inspNearest?.timelineMs ?? sideTime[selected?.side ?? "L"];
  const inspVideoFrame = inspNearest?.frameIndex ?? 0;

  const galleryItems = useMemo(() => {
    if (!event) return [] as { d: Det; f: number; ts: number; src: string }[];
    return detections
      .filter((d) => d.kind === "ai")
      .flatMap((d) => {
        const entries = buildInspFrameEntries(d, event, mediaStartOffsets).filter((e) => e.src);
        if (!entries.length) return [];
        const subset =
          entries.length === 1
            ? entries
            : [entries[0], entries[Math.floor(entries.length / 2)]];
        return subset.map((e) => ({ d, f: e.f, ts: e.ts, src: e.src }));
      });
  }, [detections, event, mediaStartOffsets]);


  const inspectorVideoEl =
    inspectorAiSide && event ? videoForSide(uiToApi(inspectorAiSide)) : null;
  const inspectorPreviewUrl = useInspectorVideoPreview(
    inspectorAiSide,
    inspectorTimelineMs,
    inspectorVideoEl,
    !anyPlaying && !!inspectorAiSide,
  );

  const eqFor = (side: Side) =>
    aiDets.filter(
      (d) => !cls(d.classId).spark && d.side === side && sideTime[side] >= d.start && sideTime[side] <= d.end,
    );

  const stepBoth = useCallback(
    (dir: number) => {
      if (!event) return;
      pausePlayback();
      for (const side of visibleSides) {
        const dur = timelineDurationMs(side);
        seekSide(
          side,
          stepTimelineMs(sideTimesRef.current[side], dir as -1 | 1, dur),
        );
      }
    },
    [event, visibleSides],
  );

  const videoWrapRefs = useRef<Record<Side, HTMLDivElement | null>>({ L: null, R: null });

  /* keyboard */
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (e.code === "Space") {
        e.preventDefault();
        togglePlay();
      } else if (e.key === "i" || e.key === "[") {
        const t = sideTimesRef.current[activeSideRef.current];
        const side = activeSideRef.current;
        const dur = timelineDurationMs(side);
        setSelection((sel) => ({
          side,
          start: t,
          end: Math.max(sel?.side === side ? sel.end : 0, Math.min(dur, t + 800)),
        }));
      } else if (e.key === "o" || e.key === "]") {
        const t = sideTimesRef.current[activeSideRef.current];
        const side = activeSideRef.current;
        setSelection((sel) => {
          if (!sel || sel.side !== side) return { side, start: Math.max(0, t - 800), end: t };
          return t < sel.start ? { ...sel, start: t, end: sel.start } : { ...sel, end: t };
        });
      } else if (e.key === "ArrowLeft") stepBoth(-1);
      else if (e.key === "ArrowRight") stepBoth(1);
      else if (e.key === "Escape") {
        setSelection(null);
        setClipOpen(false);
        setVlmOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [stepBoth, togglePlay]);

  const togglePlaySide = (side: Side) => {
    activeSideRef.current = side;
    setActiveSide(side);
    if (playingSidesRef.current[side]) pauseSide(side);
    else playSide(side);
  };

  const seekMsForDet = useCallback(
    (d: Det, seekTimelineMs?: number) => {
      if (seekTimelineMs !== undefined) {
        return Math.max(d.start, Math.min(d.end, seekTimelineMs));
      }
      if (!event) return d.peakTs ?? d.start;
      const insp = buildInspFrameEntries(d, event, mediaStartOffsets).map((e) => ({ ts: e.ts }));
      return seekMsForDetection(d, insp);
    },
    [event, mediaStartOffsets],
  );

  const seekDetTimeline = useCallback(
    async (d: Det, seekTimelineMs?: number) => {
      const ms = seekMsForDet(d, seekTimelineMs);
      await seekSideTo(d.side, ms);
    },
    [seekMsForDet, seekSideTo],
  );

  const stepInspectorFrame = useCallback(
    (dir: -1 | 1) => {
      if (!selected || selected.kind !== "ai") return;
      pausePlayback();
      const frames = detFrameSamples(selected);
      if (!frames.length) {
        const dur = timelineDurationMs(selected.side);
        seekSide(
          selected.side,
          stepTimelineMs(sideTimesRef.current[selected.side], dir, dur),
        );
        return;
      }
      const next = stepAvailableFrameTimeline(
        frames,
        sideTimesRef.current[selected.side],
        dir,
      );
      if (next !== null) seekSide(selected.side, next);
    },
    [selected, detFrameSamples],
  );

  const selectDet = useCallback(
    (id: string, seek = true, seekTimelineMs?: number) => {
      const d = all.find((x) => x.id === id);
      if (!d) return;
      setSelectedId(id);
      activeSideRef.current = d.side;
      setActiveSide(d.side);
      if (seek) pausePlayback();
      if (seek && d.kind === "ai") void seekDetTimeline(d, seekTimelineMs);
      else if (seek) void seekSideTo(d.side, d.start);
    },
    [all, seekDetTimeline, seekSideTo],
  );

  useEffect(() => {
    if (!event || selectedId) return;
    const firstSpark = detections.find((d) => d.kind === "ai" && cls(d.classId).spark);
    if (firstSpark) selectDet(firstSpark.id);
  }, [event?.event_id, detections, selectedId, selectDet]);

  const stageBar = () => {
    if (!selection) {
      message.warning("Select a range on a timeline first.");
      return;
    }
    const d = mkStaged({
      classId: pickedClass,
      side: selection.side,
      start: Math.round(selection.start),
      end: Math.round(selection.end),
    });
    setStaged((s) => [...s, d]);
    setSelectedId(d.id);
    setSelection(null);
    message.info(`Staged ${cls(pickedClass).name} (${d.side}) — ${Math.round(d.end - d.start)} ms.`);
  };

  const goNext = useCallback(async () => {
    if (!event) return;
    setAdvancing(true);
    try {
      const nextId = await fetchNextUnverified({
        event_id: event.event_id,
        sort_key: event.sort_key,
      });
      if (nextId) navigate(`/verify/${nextId}`);
      else {
        message.success("No more unverified events 🎉");
        navigate("/alarm-queue");
      }
    } catch {
      message.error("Could not load next event");
    } finally {
      setAdvancing(false);
    }
  }, [event, navigate, message]);

  /** Runs `go` (leaving this alarm), first asking to discard any labels not saved yet. */
  const guardStaged = (go: () => void) => {
    if (staged.length) {
      modal.confirm({
        title: "Discard labels not saved?",
        content: `${staged.length} new label${staged.length > 1 ? "s" : ""} will be lost.`,
        okText: "Discard & continue",
        cancelText: "Cancel",
        onOk: () => {
          setStaged([]);
          go();
        },
      });
      return;
    }
    go();
  };

  const tryNext = () => guardStaged(() => void goNext());

  const verdictPayloadForDet = (d: Det) => {
    const api = uiToApi(d.side);
    const start_ms = Math.round(videoMsFromTimeline(d.side, d.start));
    const end_ms = Math.round(videoMsFromTimeline(d.side, d.end));
    return {
      detection_id: d.id,
      side: api,
      start_ms: Math.min(start_ms, end_ms),
      end_ms: Math.max(start_ms, end_ms, start_ms + 40),
    };
  };

  const setVerdict = async (d: Det, v: "correct" | "incorrect") => {
    if (!event || d.kind !== "ai") return;
    setSaving(true);
    try {
      const updated = await submitVerdict(event.event_id, v, verdictPayloadForDet(d), {
        labelStudioProjectId: labelStudio.projectId,
        totalAiDetections: aiDets.length,
      });
      setEvent(updated);
      const mapped = mapEventToDetections(updated, mediaStartOffsetRef.current);
      setDetections(mapped);
      const match = mapped.find((x) => x.id === d.id) ?? mapped.find((x) => x.kind === "ai" && x.classId === d.classId && x.side === d.side);
      if (match) setSelectedId(match.id);
      message.success(verdictSuccessMessage(updated));
    } catch {
      message.error("Could not save verdict");
    } finally {
      setSaving(false);
    }
  };

  const setAllCorrect = async () => {
    if (!event) return;
    setSaving(true);
    try {
      let current = event;
      for (const d of aiDets.filter((x) => !x.verdict)) {
        current = await submitVerdict(
          event.event_id,
          "correct",
          verdictPayloadForDet(d),
          { labelStudioProjectId: labelStudio.projectId, totalAiDetections: aiDets.length },
        );
      }
      setEvent(current);
      setDetections(mapEventToDetections(current, mediaStartOffsetRef.current));
      message.success("All detections marked correct — raw segment clips sent where configured.");
    } catch {
      message.error("Could not save verdicts");
    } finally {
      setSaving(false);
    }
  };

  const revertIncorrect = (d: Det) => {
    setDetections((prev) =>
      prev.map((x) => (x.id === d.id ? { ...x, verdict: null, lsTaskId: null, pendingSync: false } : x)),
    );
    message.info(d.lsTaskId ? `Reverted local verdict (task #${d.lsTaskId} unchanged).` : "Reverted.");
  };

  const restageSaved = (d: Det) => {
    setDetections((prev) => prev.filter((x) => x.id !== d.id));
    const { kind: _k, ...rest } = d;
    const s = mkStaged(rest);
    setStaged((prev) => [...prev, s]);
    setSelectedId(s.id);
    message.info("Re-staged on timeline only (not persisted).");
  };

  const deleteSaved = (d: Det) => {
    setDetections((prev) => prev.filter((x) => x.id !== d.id));
    setSelectedId(null);
    message.info("Bar removed from view only (not persisted).");
  };

  const runVlm = async () => {
    if (!event) return;
    setAnalyzing(true);
    try {
      const updated = await runEventVlm(event.event_id);
      setEvent(updated);
      setDetections(mapEventToDetections(updated, mediaStartOffsetRef.current));
      setVlmOpen(true);
    } catch (e) {
      message.error(`AI Validation failed: ${(e as Error).message}`);
    } finally {
      setAnalyzing(false);
    }
  };

  const handleComment = async () => {
    if (!event || !commentText.trim()) return;
    const updated = await addComment(event.event_id, commentText.trim());
    setEvent(updated);
    setCommentText("");
    message.success("Comment added");
  };

  const confirmSetAllCorrect = () => {
    modal.confirm({
      title: "Are you sure you want to label all detections as correct?",
      okText: "Yes, label all",
      cancelText: "Cancel",
      onOk: () => void setAllCorrect(),
    });
  };

  const runSparkDetection = async () => {
    if (!event) return;
    setDetectingSpark(true);
    try {
      const updated = await runEventSparkDetection(event.event_id);
      setEvent(updated);
      setDetections(mapEventToDetections(updated, mediaStartOffsetRef.current));
    } catch (e) {
      message.error(`Spark detection failed: ${(e as Error).message}`);
    } finally {
      setDetectingSpark(false);
    }
  };

  const lsTaskUrl =
    labelStudio.openUrl && event?.retrain?.task_id
      ? `${labelStudio.openUrl}?task=${event.retrain.task_id}`
      : null;

  const taskUrl = (taskId: number | null) =>
    labelStudio.openUrl && taskId ? `${labelStudio.openUrl}?task=${taskId}` : null;

  const vlmEvidenceFor = (d: Det) => {
    if (!event) return "";
    const side = event.model_prediction.sides?.[apiSide(d.side)];
    return side?.evidence?.trim() ?? "";
  };


  const onVideoLoadedMetadata = (side: Side, api: ApiSide, durationMs: number) => {
    if (api === "left") {
      leftDur.current = durationMs;
      setLeftDurationMs(durationMs);
    } else {
      rightDur.current = durationMs;
      setRightDurationMs(durationMs);
    }
    setMediaErrors((prev) => ({ ...prev, [side]: null }));
  };

  /** Loads the video again and goes back to where it was. */
  const reloadVideo = (side: Side, el: HTMLVideoElement, resume: boolean) => {
    const at = videoMsFromTimeline(side, sideTimesRef.current[side]) / 1000;
    el.addEventListener(
      "loadeddata",
      () => {
        if (at > 0) el.currentTime = at;
        if (resume) void el.play().catch(() => setSidePlaying(side, false));
      },
      { once: true },
    );
    el.load();
  };

  const onVideoError = (side: Side) => {
    const el = videoForSide(uiToApi(side));
    if (!el) return;
    console.warn(`Video ${side} failed: code ${el.error?.code}`, el.error?.message);
    const resume = playingSidesRef.current[side];
    setSidePlaying(side, false);
    // Most failures are a dropped connection, so try twice more before saying so.
    if (videoRetriesRef.current[side] < 2) {
      const wait = 800 * ++videoRetriesRef.current[side];
      window.setTimeout(() => {
        if (el.isConnected && el.error) reloadVideo(side, el, resume);
      }, wait);
      return;
    }
    setMediaErrors((prev) => ({ ...prev, [side]: "The video did not load" }));
  };

  const retryVideo = (side: Side) => {
    const el = videoForSide(uiToApi(side));
    if (!el) return;
    videoRetriesRef.current[side] = 0;
    setMediaErrors((prev) => ({ ...prev, [side]: null }));
    reloadVideo(side, el, false);
  };

  return {
    id,
    navigate,
    dark,
    labelStudio,
    event,
    dbAlarm,
    reload: () => id && loadEvent(id),
    loading,
    loadFailed,
    saving,
    advancing,
    analyzing,
    detectingSpark,
    setDetectingSpark,
    setEvent,
    setDetections,
    clipOpen,
    setClipOpen,
    vlmOpen,
    setVlmOpen,
    loop,
    setLoop,
    view,
    setView,
    activeSide,
    setActiveSide,
    activeSideRef,
    sideTime,
    sidePlaying,
    selection,
    setSelection,
    pickedClass,
    setPickedClass,
    detections,
    setStaged,
    staged,
    selectedId,
    setSelectedId,
    mediaErrors,
    commentText,
    setCommentText,
    ganttDurMs,
    timelineDurationMs,
    videoMsFromTimeline,
    timelineMsFromVideo,
    isSidePlayable,
    visibleSides,
    anyPlaying,
    togglePlay,
    stepBoth,
    playSide,
    seekSide,
    togglePlaySide,
    all,
    selected,
    aiDets,
    eventVerified,
    lsJobs,
    sparkResult,
    vlmRun,
    galleryItems,
    inspectorPreviewUrl,
    inspectorSegmentFrames,
    inspVideoFrame,
    stepInspectorFrame,
    selectDet,
    stageBar,
    tryNext,
    guardStaged,
    setAllCorrect,
    setVerdict,
    revertIncorrect,
    restageSaved,
    deleteSaved,
    runVlm,
    runSparkDetection,
    handleComment,
    confirmSetAllCorrect,
    taskUrl,
    vlmEvidenceFor,
    inspectorTimelineMs,
    leftRef,
    rightRef,
    videoWrapRefs,
    onVideoLoadedMetadata,
    onVideoLoadedData: (api: ApiSide) => {
      refreshPlayableExtents(api);
      initMediaTimeline(api);
    },
    onVideoProgress: refreshPlayableExtents,
    onVideoError,
    retryVideo,
    onVideoTimeUpdate: (side: Side, api: ApiSide) => {
      const el = videoForSide(api);
      if (!el || !playingSidesRef.current[side]) return;
      applySideTime(side, timelineMsFromVideo(side, el.currentTime * 1000));
    },
    onVideoPlay: (side: Side) => setSidePlaying(side, true),
    onVideoPause: (side: Side) => setSidePlaying(side, false),
  };
}
