import { CaretRightOutlined, ExpandOutlined, PauseOutlined, VideoCameraOutlined } from "@ant-design/icons";
import type { RefObject } from "react";
import type { EventView } from "../../api";
import { mediaUrl } from "../../api";
import { playbackMp4ForSide } from "./playbackVideo";
import { fmtTimelineMs } from "./fmt";
import type { ApiSide } from "./mapEventToDetections";
import type { UiSide as Side } from "./mapEventToDetections";
import type { LaneFilter } from "./verificationConstants";
import { SIDE_COLOR } from "./VerificationSection";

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

/** The camera videos, side by side (or one, large), inside the dark stage. */
export function VerificationVideoPanel(props: VerificationVideoPanelProps) {
  const {
    event,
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

  const single = visibleSides.length === 1;

  const renderSide = (side: Side) => {
    const api: ApiSide = side === "L" ? "left" : "right";
    const playable = isSidePlayable(side);
    const url = mediaUrl(playbackMp4ForSide(event, side)) || "";
    const ref = side === "L" ? leftRef : rightRef;
    const active = !single && activeSide === side;

    return (
      <div
        key={side}
        className={`vf-video${single ? " vf-video-single" : ""}${active ? " vf-video-active" : ""}`}
        ref={(el) => {
          if (videoWrapRefs.current) videoWrapRefs.current[side] = el;
        }}
        onClick={() => {
          activeSideRef.current = side;
          setActiveSide(side);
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
            onLoadedMetadata={(e) => onVideoLoadedMetadata(side, api, e.currentTarget.duration * 1000)}
            onLoadedData={() => onVideoLoadedData(api)}
            onProgress={() => onVideoProgress(api)}
            onError={() => onVideoError(side)}
            onTimeUpdate={() => onVideoTimeUpdate(side, api)}
            onPlay={() => onVideoPlay(side)}
            onPause={() => onVideoPause(side)}
          />
        ) : (
          <div className="vf-video-empty">
            <VideoCameraOutlined />
            No footage from the {side === "L" ? "left" : "right"} camera
          </div>
        )}
        <div className="vf-video-badge">
          <span className="vf-side-dot" style={{ background: SIDE_COLOR[side] }} />
          {side === "L" ? "LEFT" : "RIGHT"}
          {timelineDurationMs(side) > 0 ? ` · ${fmtTimelineMs(sideTime[side])}` : ""}
        </div>
        {mediaErrors[side] && <div className="vf-video-error">{mediaErrors[side]}</div>}
        {playable && (
          <div className="vf-video-tools">
            <button
              type="button"
              className="vf-icon-btn"
              aria-label={sidePlaying[side] ? "Pause this camera" : "Play this camera"}
              onClick={(e) => {
                e.stopPropagation();
                togglePlaySide(side);
              }}
            >
              {sidePlaying[side] ? <PauseOutlined /> : <CaretRightOutlined />}
            </button>
            <button
              type="button"
              className="vf-icon-btn"
              aria-label="Full screen"
              onClick={(e) => {
                e.stopPropagation();
                const el = videoWrapRefs.current?.[side];
                if (!el) return;
                if (document.fullscreenElement) void document.exitFullscreen();
                else void el.requestFullscreen();
              }}
            >
              <ExpandOutlined />
            </button>
          </div>
        )}
      </div>
    );
  };

  return <div className="vf-stage-videos">{visibleSides.map(renderSide)}</div>;
}
