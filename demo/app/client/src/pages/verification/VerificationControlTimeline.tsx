import { PauseCircleFilled, PlayCircleFilled } from "@ant-design/icons";
import { Button, Card, Select, Space } from "antd";
import { useRef } from "react";
import { CLASSES } from "./mapEventToDetections";
import type { UiSide as Side } from "./mapEventToDetections";
import { ganttTickTimes, pctOfDuration } from "./fmt";
import { VERIFICATION_COL_GAP, VERIFICATION_LABEL_COL } from "./verificationConstants";

export interface VerificationControlTimelineProps {
  dark: boolean;
  ganttDurMs: number;
  visibleSides: Side[];
  sidePlaying: Record<Side, boolean>;
  sideTime: Record<Side, number>;
  selection: { start: number; end: number; side: Side } | null;
  pickedClass: string;
  setPickedClass: (id: string) => void;
  onStageBar: () => void;
  timelineDurationMs: (side: Side) => number;
  seekSide: (side: Side, ms: number) => void;
  playSide: (side: Side, fromMs?: number) => Promise<void>;
  togglePlaySide: (side: Side) => void;
  setSelection: React.Dispatch<
    React.SetStateAction<{ start: number; end: number; side: Side } | null>
  >;
}

export function VerificationControlTimeline(props: VerificationControlTimelineProps) {
  const {
    dark,
    ganttDurMs,
    visibleSides,
    sidePlaying,
    sideTime,
    selection,
    pickedClass,
    setPickedClass,
    onStageBar,
    timelineDurationMs,
    seekSide,
    playSide,
    setSelection,
  } = props;

  const railRefs = useRef<Record<Side, HTMLDivElement | null>>({ L: null, R: null });
  const railCls = dark ? "arc-rail arc-rail-dark" : "arc-rail";
  const pctGantt = (ms: number) => pctOfDuration(ms, ganttDurMs);
  const pctSide = (side: Side, ms: number) =>
    pctOfDuration(ms, timelineDurationMs(side));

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

  const ticks = ganttTickTimes(ganttDurMs);

  const railBlock = (side: Side, last: boolean) => (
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
        background: side === "L" ? "rgba(255, 77, 79, 0.2)" : "rgba(82, 196, 26, 0.2)",
      }}
      onMouseDown={onCtlDown(side)}
      onDoubleClick={onCtlDouble(side)}
    >
      {sideTickMarks(side).map((ms) => (
        <div
          key={ms}
          style={{
            position: "absolute",
            top: 0,
            bottom: 0,
            left: pctSide(side, ms),
            width: 1,
            background: dark ? "#4a4a4a" : ms % 2000 === 0 ? "#b0b0b0" : "#cfcfcf",
            pointerEvents: "none",
          }}
        />
      ))}
      {selection?.side === side && (
        <div
          style={{
            position: "absolute",
            top: 0,
            bottom: 0,
            left: pctSide(side, selection.start),
            width: pctSide(side, selection.end - selection.start),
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
          left: pctSide(side, sideTime[side]),
          width: 2,
          background: side === "L" ? "#ff4d4f" : "#52c41a",
          pointerEvents: "none",
          zIndex: 6,
        }}
      />
      <div
        className="vp-grab-dot"
        onMouseDown={dotDrag(side)}
        style={{
          left: pctSide(side, sideTime[side]),
          top: side === "L" ? -14 : undefined,
          bottom: side === "R" ? -14 : undefined,
          background: side === "L" ? "#ff4d4f" : "#52c41a",
        }}
      />
    </div>
  );

  return (
    <Card size="small" title="Timeline" style={{ marginBottom: 12 }}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: `${VERIFICATION_LABEL_COL}px 1fr`,
          columnGap: VERIFICATION_COL_GAP,
        }}
      >
        <div>
          {visibleSides.map((side) => (
            <div
              key={side}
              style={{
                display: "grid",
                gridTemplateColumns: "48px 36px",
                columnGap: 12,
                alignItems: "center",
                height: 36,
                marginBottom: side === visibleSides[visibleSides.length - 1] ? 0 : 4,
              }}
            >
              <span style={{ fontSize: 12, fontWeight: 700, color: side === "L" ? "#ff4d4f" : "#52c41a" }}>
                {side === "L" ? "LEFT" : "RIGHT"}
              </span>
              <Button
                icon={sidePlaying[side] ? <PauseCircleFilled /> : <PlayCircleFilled />}
                onClick={() => (sidePlaying[side] ? seekSide(side, sideTime[side]) : playSide(side))}
                style={{ height: 36, width: 36, padding: 0 }}
              />
            </div>
          ))}
        </div>
        <div style={{ position: "relative" }}>
          {visibleSides.map((side) => railBlock(side, side === visibleSides[visibleSides.length - 1]))}
          <div style={{ position: "relative", height: 16 }}>
            {ticks.map((ms) => (
              <span
                key={ms}
                style={{
                  position: "absolute",
                  left: pctGantt(ms),
                  transform: "translateX(-50%)",
                  fontSize: 10,
                  color: "#999",
                }}
              >
                {(ms / 1000).toFixed(ms % 1000 === 0 ? 0 : 1)}s
              </span>
            ))}
          </div>
        </div>
      </div>
      <Space wrap style={{ marginTop: 8 }}>
        <Select
          value={pickedClass}
          onChange={setPickedClass}
          style={{ minWidth: 220 }}
          options={CLASSES.map((c) => ({ value: c.id, label: c.name }))}
        />
        <Button type="primary" onClick={onStageBar}>
          + Add to timeline
        </Button>
      </Space>
    </Card>
  );
}