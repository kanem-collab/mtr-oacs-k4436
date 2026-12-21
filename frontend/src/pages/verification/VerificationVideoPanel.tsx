import { ExpandOutlined, PauseCircleFilled, PlayCircleFilled } from "@ant-design/icons";
import { Button, Card, Tag } from "antd";
import type { RefObject } from "react";
import type { EventView } from "../../api";
import { mediaUrl } from "../../api";
import { playbackMp4ForSide } from "./playbackVideo";
import { fmtTimelineMs } from "./fmt";
import type { ApiSide } from "./mapEventToDetections";
import type { UiSide as Side } from "./mapEventToDetections";
import type { LaneFilter } from "./verificationConstants";

export interface VerificationVideoPanelProps {
  event: EventView;
  view: LaneFilter;
  visibleSides: Side[];
  activeSide: Side;
  setActiveSide: (s: Side) => void;
  activeSideRef: RefObject<Side>;
  sideTime: Record<Side, number>;
  sidePlaying: Record<Side, boolean>;
  mediaErrors: Record<Side, string | null>;
  isSidePlayable: (side: Side) => boolean;
  timelineDurationMs: (side: Side) => number;
  leftRef: RefObject<HTMLVideoElement | null>;
  rightRef: RefObject<HTMLVideoElement | null>;
  videoWrapRefs: RefObject<Record<Side, HTMLDivElement | null>>;
  onVideoLoadedMetadata: (side: Side, api: ApiSide, durationMs: number) => void;
  onVideoLoadedData: (api: ApiSide) => void;
  onVideoProgress: (api: ApiSide) => void;
  onVideoError: (side: Side) => void;
  onVideoTimeUpdate: (side: Side, api: ApiSide) => void;
  onVideoPlay: (side: Side) => void;
  onVideoPause: (side: Side) => void;
  togglePlaySide: (side: Side) => void;
}

export function VerificationVideoPanel(props: VerificationVideoPanelProps) {
  const {
    event,
    view,
    visibleSides,
    activeSide,
    setActiveSide,
    activeSideRef,
    sideTime,
    sidePlaying,
    mediaErrors,
    isSidePlayable,
    timelineDurationMs,
    leftRef,
    rightRef,
    videoWrapRefs,
    onVideoLoadedMetadata,
    onVideoLoadedData,
    onVideoProgress,
    onVideoError,
    onVideoTimeUpdate,
    onVideoPlay,
    onVideoPause,
    togglePlaySide,
  } = props;

  const renderSide = (side: Side) => {
    const api: ApiSide = side === "L" ? "left" : "right";
    const playable = isSidePlayable(side);
    const url = mediaUrl(playbackMp4ForSide(event, side)) || "";
    const ref = side === "L" ? leftRef : rightRef;
    const active = activeSide === side || visibleSides.length === 1;

    return (
      <div
        key={side}
        className="video-frame"
        ref={(el) => {
          if (videoWrapRefs.current) videoWrapRefs.current[side] = el;
        }}
        onClick={() => {
          activeSideRef.current = side;
          setActiveSide(side);
        }}
        style={{
          flex: "1 1 0",
          maxWidth: visibleSides.length === 1 ? "calc(50% - 5px)" : undefined,
          aspectRatio: "16 / 9",
          background: "#000",
          boxShadow: active ? "0 0 0 2px #1677ff" : "0 0 0 1px rgba(0,0,0,.12)",
          cursor: "pointer",
          position: "relative",
        }}
      >
        {playable ? (
          <video
            key={`${event.event_id}-${side}`}
            ref={ref}
            src={url}
            preload="auto"
            playsInline
            muted
            onLoadedMetadata={(e) => {
              const el = e.currentTarget;
              onVideoLoadedMetadata(side, api, el.duration * 1000);
            }}
            onLoadedData={() => onVideoLoadedData(api)}
            onProgress={() => onVideoProgress(api)}
            onError={() => onVideoError(side)}
            onTimeUpdate={(e) => onVideoTimeUpdate(side, api)}
            onPlay={() => onVideoPlay(side)}
            onPause={() => onVideoPause(side)}
            style={{ width: "100%", height: "100%", objectFit: "contain" }}
          />
        ) : (
          <div style={{ color: "#fff", textAlign: "center", paddingTop: "35%" }}>
            <Tag color="error">Media unavailable</Tag>
          </div>
        )}
        <div
          className="video-badge"
          style={{
            top: "auto",
            bottom: 8,
            left: side === "L" ? 8 : "auto",
            right: side === "R" ? 8 : "auto",
          }}
        >
          {side === "L" ? "LEFT" : "RIGHT"}
          {timelineDurationMs(side) > 0 ? ` · ${fmtTimelineMs(sideTime[side])}` : ""}
        </div>
        {mediaErrors[side] && (
          <div className="video-ended-overlay">
            <Tag color="error">{mediaErrors[side]}</Tag>
          </div>
        )}
        <div style={{ position: "absolute", top: 8, right: 8, display: "flex", gap: 4, zIndex: 5 }}>
          <Button
            size="small"
            type="text"
            icon={sidePlaying[side] ? <PauseCircleFilled /> : <PlayCircleFilled />}
            style={{ color: "#fff", background: "rgba(0,0,0,.5)" }}
            onClick={(e) => {
              e.stopPropagation();
              togglePlaySide(side);
            }}
          />
          <Button
            size="small"
            type="text"
            icon={<ExpandOutlined />}
            style={{ color: "#fff", background: "rgba(0,0,0,.5)" }}
            onClick={(e) => {
              e.stopPropagation();
              const el = videoWrapRefs.current?.[side];
              if (!el) return;
              if (document.fullscreenElement) void document.exitFullscreen();
              else void el.requestFullscreen();
            }}
          />
        </div>
      </div>
    );
  };

  return (
    <Card
      size="small"
      title={`Video — ${view === "both" ? "Both" : view === "L" ? "Left" : "Right"}`}
      style={{ marginBottom: 12 }}
    >
      <div
        style={{
          display: "flex",
          gap: 10,
          justifyContent: visibleSides.length === 1 ? "center" : "flex-start",
        }}
      >
        {visibleSides.map(renderSide)}
      </div>
    </Card>
  );
}