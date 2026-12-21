import { useEffect, useRef } from "react";
import type { ArcSegment } from "../api";
import { useCallbackRef } from "./useCallbackRef";

interface Props {
  durationMs: number;
  currentMs: number;
  segments: ArcSegment[];
  eventId?: string;
  newSegmentView?: ArcSegment["view"];
  existingSegmentIds?: string[];
  activeSegmentId?: string | null;
  brightness?: number[];
  dark?: boolean;
  /** Vertical markers above the rail where each clip ends (when lengths differ). */
  clipEndMarkers?: Array<{ label: string; ms: number; color?: string }>;
  onSeek: (ms: number) => void;
  onChange: (segments: ArcSegment[]) => void;
  onSelectSegment?: (id: string | null) => void;
  onScrubStart?: () => void;
}

type DragKind = "create" | "move" | "resize-left" | "resize-right" | "scrub";

interface DragState {
  kind: DragKind;
  segId: string;
  startX: number;
  originStart: number;
  originEnd: number;
}

const MIN_SEG_MS = 60;

export function ArcTimeline({
  durationMs,
  currentMs,
  segments,
  eventId,
  newSegmentView = "both",
  existingSegmentIds,
  activeSegmentId,
  brightness,
  dark,
  clipEndMarkers,
  onSeek,
  onChange,
  onSelectSegment,
  onScrubStart,
}: Props) {
  const railRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<DragState | null>(null);
  const segmentsRef = useRef(segments);
  segmentsRef.current = segments;

  const onChangeRef = useCallbackRef(onChange);
  const onSeekRef = useCallbackRef(onSeek);
  const onSelectRef = useCallbackRef((id: string | null) => onSelectSegment?.(id));
  const onScrubStartRef = useCallbackRef(() => onScrubStart?.());

  const msFromX = (clientX: number) => {
    const rail = railRef.current;
    if (!rail || durationMs <= 0) return 0;
    const rect = rail.getBoundingClientRect();
    const ratio = (clientX - rect.left) / rect.width;
    return Math.max(0, Math.min(durationMs, Math.round(ratio * durationMs)));
  };

  const applySegment = (segId: string, start: number, end: number) => {
    const lo = Math.max(0, Math.round(Math.min(start, end)));
    const hi = Math.min(durationMs, Math.round(Math.max(start, end)));
    const segs = segmentsRef.current.map((s) => ({ ...s }));
    const seg = segs.find((s) => s.segment_id === segId);
    if (!seg) return;
    seg.start_ms = lo;
    seg.end_ms = hi;
    seg.duration_ms = Math.max(0, hi - lo);
    onChangeRef(segs);
  };

  const onMouseMove = (e: MouseEvent) => {
    const drag = dragRef.current;
    if (!drag) return;
    const ms = msFromX(e.clientX);

    if (drag.kind === "scrub") {
      onSeekRef(ms);
      return;
    }

    if (drag.kind === "create" || drag.kind === "resize-right") {
      applySegment(drag.segId, drag.originStart, ms);
    } else if (drag.kind === "resize-left") {
      applySegment(drag.segId, ms, drag.originEnd);
    } else if (drag.kind === "move") {
      const delta = ms - msFromX(drag.startX);
      const width = drag.originEnd - drag.originStart;
      let ns = drag.originStart + delta;
      ns = Math.max(0, Math.min(durationMs - width, ns));
      applySegment(drag.segId, ns, ns + width);
    }
  };

  const endDrag = () => {
    const drag = dragRef.current;
    if (drag) {
      const seg = segmentsRef.current.find((s) => s.segment_id === drag.segId);
      if (drag.kind === "create") {
        if (!seg || seg.duration_ms < MIN_SEG_MS) {
          onChangeRef(segmentsRef.current.filter((s) => s.segment_id !== drag.segId));
          if (seg) onSeekRef(seg.start_ms);
        }
      }
    }
    dragRef.current = null;
    window.removeEventListener("mousemove", onMouseMove);
    window.removeEventListener("mouseup", endDrag);
  };

  const startDrag = (drag: DragState) => {
    dragRef.current = drag;
    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", endDrag);
  };

  // Only detach listeners on unmount — not when parent re-renders.
  useEffect(() => {
    return () => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", endDrag);
    };
  }, []);

  const nextSegId = () => {
    let n = 1;
    const ids = new Set(existingSegmentIds ?? segmentsRef.current.map((s) => s.segment_id));
    while (ids.has(`seg-${n}`)) n++;
    return `seg-${n}`;
  };

  const onRailMouseDown = (e: React.MouseEvent) => {
    if (e.button !== 0) return;
    // Ignore clicks on existing segments (they stopPropagation).
    const ms = msFromX(e.clientX);
    const id = nextSegId();
    const newSeg: ArcSegment = {
      event_id: eventId ?? segments[0]?.event_id ?? "",
      segment_id: id,
      view: newSegmentView,
      start_ms: ms,
      end_ms: ms,
      duration_ms: 0,
      reviewer: null,
      reviewed_at: null,
    };
    onChangeRef([...segmentsRef.current, newSeg]);
    onSelectRef(id);
    startDrag({ kind: "create", segId: id, startX: e.clientX, originStart: ms, originEnd: ms });
  };

  const pct = (ms: number) => `${(ms / Math.max(1, durationMs)) * 100}%`;

  const tickInterval = durationMs > 8000 ? 1000 : durationMs > 3000 ? 500 : 250;
  const ticks: number[] = [];
  for (let t = 0; t <= durationMs; t += tickInterval) ticks.push(t);

  return (
    <div className="arc-timeline">
      {clipEndMarkers && clipEndMarkers.length > 0 && (
        <div className="arc-clip-markers">
          {clipEndMarkers.map((m) => (
            <div
              key={m.label}
              className="arc-clip-marker"
              style={{ left: pct(m.ms), ["--marker-color" as string]: m.color ?? "#8c8c8c" }}
              title={`${m.label} ends @ ${(m.ms / 1000).toFixed(2)}s`}
            >
              <span className="arc-clip-marker-label">{m.label}</span>
            </div>
          ))}
        </div>
      )}
      <div
        ref={railRef}
        className={dark ? "arc-rail arc-rail-dark" : "arc-rail"}
        onMouseDown={onRailMouseDown}
      >
        {clipEndMarkers?.map((m) => (
          <div
            key={`rail-${m.label}`}
            className="arc-clip-end-line"
            style={{ left: pct(m.ms), background: m.color ?? "#8c8c8c" }}
          />
        ))}

        {brightness && brightness.length > 1 && (
          <svg className="arc-brightness" viewBox="0 0 100 56" preserveAspectRatio="none">
            <polyline
              fill="none"
              stroke={dark ? "#3c89e8" : "#1677ff"}
              strokeWidth={0.7}
              opacity={0.6}
              points={brightness
                .map((b, i) => `${(i / (brightness.length - 1)) * 100},${56 - b * 50}`)
                .join(" ")}
            />
          </svg>
        )}

        {ticks.map((t) => (
          <div
            key={t}
            className="arc-tick"
            style={{ left: pct(t), height: t % 1000 === 0 ? 12 : 7 }}
          />
        ))}

        {segments.map((s) => {
          if (s.duration_ms < MIN_SEG_MS) return null;
          const active = s.segment_id === activeSegmentId;
          return (
            <div
              key={s.segment_id}
              className={active ? "arc-segment active" : "arc-segment"}
              style={{ left: pct(s.start_ms), width: pct(s.end_ms - s.start_ms) }}
              onMouseDown={(e) => {
                e.stopPropagation();
                if (e.button !== 0) return;
                onSelectRef(s.segment_id);
                startDrag({
                  kind: "move",
                  segId: s.segment_id,
                  startX: e.clientX,
                  originStart: s.start_ms,
                  originEnd: s.end_ms,
                });
              }}
            >
              <div
                className="arc-handle left"
                onMouseDown={(e) => {
                  e.stopPropagation();
                  if (e.button !== 0) return;
                  startDrag({
                    kind: "resize-left",
                    segId: s.segment_id,
                    startX: e.clientX,
                    originStart: s.start_ms,
                    originEnd: s.end_ms,
                  });
                }}
              />
              <div
                className="arc-handle right"
                onMouseDown={(e) => {
                  e.stopPropagation();
                  if (e.button !== 0) return;
                  startDrag({
                    kind: "resize-right",
                    segId: s.segment_id,
                    startX: e.clientX,
                    originStart: s.start_ms,
                    originEnd: s.end_ms,
                  });
                }}
              />
            </div>
          );
        })}

        <div className="arc-playhead" style={{ left: pct(currentMs) }}>
          <div
            className="arc-playhead-grab"
            title="Drag to scrub"
            onMouseDown={(e) => {
              e.stopPropagation();
              if (e.button !== 0) return;
              onScrubStartRef();
              onSeekRef(msFromX(e.clientX));
              startDrag({
                kind: "scrub",
                segId: "",
                startX: e.clientX,
                originStart: 0,
                originEnd: 0,
              });
            }}
          />
        </div>
      </div>

      <div style={{ position: "relative", height: 18, marginTop: 2 }}>
        {ticks
          .filter((t) => t % 1000 === 0)
          .map((t) => (
            <span key={t} className="arc-tick-label" style={{ left: pct(t) }}>
              {(t / 1000).toFixed(0)}s
            </span>
          ))}
      </div>
    </div>
  );
}
