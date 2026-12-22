import {
  CaretRightOutlined,
  CheckOutlined,
  DashboardOutlined,
  PauseOutlined,
  StepBackwardOutlined,
  StepForwardOutlined,
} from "@ant-design/icons";
import { ConfigProvider, Dropdown, Tooltip, theme } from "antd";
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

const SPEEDS = [0.1, 0.25, 0.5, 0.75, 1, 1.5, 2];

const LoopIcon = () => (
  <svg
    viewBox="0 0 24 24"
    width="17"
    height="17"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden
  >
    <path d="m17 2 4 4-4 4" />
    <path d="M3 11v-1a4 4 0 0 1 4-4h14" />
    <path d="m7 22-4-4 4-4" />
    <path d="M21 13v1a4 4 0 0 1-4 4H3" />
  </svg>
);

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
          className={`vf-t-btn vf-loop${loop ? " vf-t-on" : ""}`}
          aria-label="Loop"
          aria-pressed={loop}
          onClick={() => setLoop((l) => !l)}
        >
          <LoopIcon />
        </button>
      </Tooltip>
      <span className="vf-time">
        {fmtTimelineMs(sideTime[activeSide])} <span>/ {fmtTimelineMs(timelineDurationMs(activeSide))}</span>
      </span>
      {/* The bar is dark in both themes, so its menu is too. */}
      <ConfigProvider theme={{ algorithm: theme.darkAlgorithm }}>
        <Dropdown
          trigger={["click"]}
          placement="topRight"
          menu={{
            selectable: true,
            selectedKeys: [String(speed)],
            onClick: ({ key }) => setSpeed(Number(key)),
            items: [
              {
                type: "group",
                label: "Playback speed",
                children: SPEEDS.map((s) => ({
                  key: String(s),
                  icon: <CheckOutlined style={{ visibility: s === speed ? "visible" : "hidden" }} />,
                  label: s === 1 ? "Normal" : `${s}×`,
                })),
              },
            ],
          }}
        >
          <button type="button" className="vf-t-btn vf-speed" aria-label="Playback speed" title="Playback speed">
            <DashboardOutlined />
            {speed !== 1 && `${speed}×`}
          </button>
        </Dropdown>
      </ConfigProvider>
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
