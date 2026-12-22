import { CaretRightOutlined, PauseOutlined } from "@ant-design/icons";
import { useRef } from "react";
import type { UiSide as Side } from "./mapEventToDetections";
import { pctOfDuration } from "./fmt";
import { VERIFICATION_COL_GAP, VERIFICATION_LABEL_COL } from "./verificationConstants";
import { SIDE_COLOR } from "./VerificationSection";

export interface VerificationControlTimelineProps {
  visibleSides: Side[];
  sidePlaying: Record<Side, boolean>;
  sideTime: Record<Side, number>;
  selection: { start: number; end: number; side: Side } | null;
  timelineDurationMs: (side: Side) => number;
  seekSide: (side: Side, ms: number) => void;
  playSide: (side: Side, fromMs?: number) => Promise<void>;
  /** Arcs the reviewer added. */
  marks?: { side: Side; start: number; end: number }[];
  setSelection: React.Dispatch<
    React.SetStateAction<{ start: number; end: number; side: Side } | null>
  >;
}

/**
 * The top of the timeline card: one track per camera. Click to seek, drag the handle to scrub,
 * drag across the track to select a range, double-click to play from a point.
 */
export function VerificationControlTimeline(props: VerificationControlTimelineProps) {
  const { visibleSides, sidePlaying, sideTime, selection, timelineDurationMs, seekSide, playSide, setSelection, marks = [] } = props;

  const railRefs = useRef<Record<Side, HTMLDivElement | null>>({ L: null, R: null });
  const pctSide = (side: Side, ms: number) => pctOfDuration(ms, timelineDurationMs(side));

  const timeAt = (side: Side, clientX: number) => {
    const r = railRefs.current[side]!.getBoundingClientRect();
    const dur = timelineDurationMs(side);
    return Math.max(0, Math.min(dur, ((clientX - r.left) / r.width) * dur));
  };

  const onCtlDown = (side: Side) => (e: React.MouseEvent) => {
    e.preventDefault();
    const startX = e.clientX;
    const startT = timeAt(side, e.clientX);
    let moved = false;
    const move = (ev: MouseEvent) => {
      if (Math.abs(ev.clientX - startX) > 4) moved = true;
      if (!moved) return;
      const t = timeAt(side, ev.clientX);
      setSelection({ side, start: Math.min(startT, t), end: Math.max(startT, t) });
    };
    const up = (ev: MouseEvent) => {
      if (!moved) seekSide(side, timeAt(side, ev.clientX));
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  };

  const onCtlDouble = (side: Side) => (e: React.MouseEvent) => {
    void playSide(side, timeAt(side, e.clientX));
  };

  const dotDrag = (side: Side) => (e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    const move = (ev: MouseEvent) => seekSide(side, timeAt(side, ev.clientX));
    const up = () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  };

  const sideTickMarks = (side: Side) => {
    const dur = timelineDurationMs(side);
    const step = dur <= 8000 ? 1000 : Math.ceil(dur / 6 / 1000) * 1000;
    return Array.from({ length: Math.floor(dur / step) + 1 }, (_, i) => i * step);
  };

  return (
    <div className="vf-lanes" style={{ gridTemplateColumns: `${VERIFICATION_LABEL_COL}px 1fr`, columnGap: VERIFICATION_COL_GAP }}>
      {visibleSides.map((side) => (
        <div key={side} style={{ display: "contents" }}>
          <div className="vf-lane-label" style={{ height: 34, marginBottom: 8 }}>
            <span className="vf-side-dot" style={{ background: SIDE_COLOR[side] }} />
            {side === "L" ? "Left camera" : "Right camera"}
            <button
              type="button"
              className="vf-play-mini"
              aria-label={sidePlaying[side] ? "Pause this camera" : "Play this camera"}
              onClick={() => (sidePlaying[side] ? seekSide(side, sideTime[side]) : playSide(side))}
            >
              {sidePlaying[side] ? <PauseOutlined /> : <CaretRightOutlined />}
            </button>
          </div>
          <div
            ref={(el) => {
              railRefs.current[side] = el;
            }}
            className="vf-rail"
            style={{ marginBottom: 8 }}
            onMouseDown={onCtlDown(side)}
            onDoubleClick={onCtlDouble(side)}
          >
            {sideTickMarks(side).map((ms) => (
              <div key={ms} className="vf-tick" style={{ left: pctSide(side, ms) }} />
            ))}
            {marks
              .filter((m) => m.side === side)
              .map((m) => (
                <div
                  key={`${m.start}-${m.end}`}
                  className="vf-mark"
                  style={{ left: pctSide(side, m.start), width: pctSide(side, m.end - m.start) }}
                />
              ))}
            {selection?.side === side && (
              <div
                className="vf-selection"
                style={{ left: pctSide(side, selection.start), width: pctSide(side, selection.end - selection.start) }}
              />
            )}
            <div className="vf-playhead" style={{ left: pctSide(side, sideTime[side]), background: SIDE_COLOR[side] }} />
            <div
              className="vf-grab"
              onMouseDown={dotDrag(side)}
              style={{ left: pctSide(side, sideTime[side]), background: SIDE_COLOR[side] }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}
