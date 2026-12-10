import { PauseCircleFilled, PlayCircleFilled, RetweetOutlined, StepBackwardOutlined, StepForwardOutlined } from "@ant-design/icons";
import { Button, Card, Segmented, Tooltip, Typography } from "antd";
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
}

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
  } = props;

  return (
    <Card size="small" style={{ marginBottom: 12 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        <Button
          type="primary"
          icon={anyPlaying ? <PauseCircleFilled /> : <PlayCircleFilled />}
          onClick={() => togglePlay()}
        >
          {anyPlaying ? "Pause both" : "Play both"}
        </Button>
        <Tooltip title="Loop">
          <Button icon={<RetweetOutlined />} type={loop ? "primary" : "default"} onClick={() => setLoop((l) => !l)} />
        </Tooltip>
        <Button icon={<StepBackwardOutlined />} onClick={() => stepBoth(-1)}>
          Previous frame
        </Button>
        <Button icon={<StepForwardOutlined />} onClick={() => stepBoth(1)}>
          Next frame
        </Button>
        <Typography.Text style={{ fontVariantNumeric: "tabular-nums" }}>
          {fmtTimelineMs(sideTime[activeSide])} / {fmtTimelineMs(timelineDurationMs(activeSide))}
        </Typography.Text>
        <div style={{ flex: 1 }} />
        <Segmented
          value={view}
          onChange={(v) => {
            setView(v as LaneFilter);
            if (v !== "both") setActiveSide(v as Side);
          }}
          options={[
            { label: "Both", value: "both" },
            { label: "Left", value: "L" },
            { label: "Right", value: "R" },
          ]}
        />
      </div>
    </Card>
  );
}