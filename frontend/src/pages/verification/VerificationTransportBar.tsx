import {
  CaretRightOutlined,
  PauseOutlined,
  RetweetOutlined,
  StepBackwardOutlined,
  StepForwardOutlined,
} from "@ant-design/icons";
import { Tooltip } from "antd";
import { fmtTimelineMs } from "./fmt";
import type { LaneFilter } from "./verificationConstants";
import type { UiSide as Side } from "./mapEventToDetections";

export interface VerificationTransportBarProps {
  anyPlaying: boolean;
  loop: boolean;
  setLoop: React.Dispatch<React.SetStateAction<boolean>>;
  stepBoth: (dir: number) => void;
  togglePlay: () => void;
  activeSide: Side;
  sideTime: Record<Side, number>;
  timelineDurationMs: (side: Side) => number;
  view: LaneFilter;
  setView: (v: LaneFilter) => void;
  setActiveSide: (s: Side) => void;
  speed: number;
  setSpeed: (speed: number) => void;
}

const VIEWS: { value: LaneFilter; label: string }[] = [
  { value: "both", label: "Both" },
  { value: "L", label: "Left" },
  { value: "R", label: "Right" },
];

const SPEEDS = [1, 0.5, 0.25, 0.1];

/** Play, frame steps, loop, speed, the time and the camera view: the bottom of the video stage. */
export function VerificationTransportBar(props: VerificationTransportBarProps) {
  const {
    anyPlaying,
    loop,
    setLoop,
    stepBoth,
    togglePlay,
    activeSide,
    sideTime,
    timelineDurationMs,
    view,
    setView,
    setActiveSide,
    speed,
    setSpeed,
  } = props;

  return (
    <div className="vf-transport">
      <Tooltip title={anyPlaying ? "Pause (Space)" : "Play both cameras (Space)"}>
        <button
          type="button"
          className="vf-t-btn vf-t-primary"
          aria-label={anyPlaying ? "Pause" : "Play both cameras"}
          onClick={() => togglePlay()}
        >
          {anyPlaying ? <PauseOutlined /> : <CaretRightOutlined />}
        </button>
      </Tooltip>
      <Tooltip title="Previous frame (←)">
        <button type="button" className="vf-t-btn" aria-label="Previous frame" onClick={() => stepBoth(-1)}>
          <StepBackwardOutlined />
        </button>
      </Tooltip>
      <Tooltip title="Next frame (→)">
        <button type="button" className="vf-t-btn" aria-label="Next frame" onClick={() => stepBoth(1)}>
          <StepForwardOutlined />
        </button>
      </Tooltip>
      <Tooltip title={loop ? "Loop is on" : "Loop"}>
        <button
          type="button"
          className={`vf-t-btn${loop ? " vf-t-on" : ""}`}
          aria-label="Loop"
          aria-pressed={loop}
          onClick={() => setLoop((l) => !l)}
        >
          <RetweetOutlined />
        </button>
      </Tooltip>
      <span className="vf-time">
        {fmtTimelineMs(sideTime[activeSide])} <span>/ {fmtTimelineMs(timelineDurationMs(activeSide))}</span>
      </span>
      <div className="vf-seg vf-seg-speed" role="group" aria-label="Playback speed">
        {SPEEDS.map((s) => (
          <button key={s} type="button" aria-pressed={speed === s} onClick={() => setSpeed(s)}>
            {s}×
          </button>
        ))}
      </div>
      <div className="vf-seg" role="group" aria-label="Cameras shown">
        {VIEWS.map((o) => (
          <button
            key={o.value}
            type="button"
            aria-pressed={view === o.value}
            onClick={() => {
              setView(o.value);
              if (o.value !== "both") setActiveSide(o.value);
            }}
          >
            {o.label}
          </button>
        ))}
      </div>
    </div>
  );
}
