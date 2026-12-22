import { CaretRightOutlined, ExpandOutlined, PauseOutlined, VideoCameraOutlined } from "@ant-design/icons";
import { useEffect, type RefObject } from "react";
import type { EventView } from "../../api";
import { mediaUrl } from "../../api";
import { playbackMp4ForSide } from "./playbackVideo";
import { fmtTimelineMs } from "./fmt";
import type { ApiSide } from "./mapEventToDetections";
import type { UiSide as Side } from "./mapEventToDetections";
import type { LaneFilter } from "./verificationConstants";
import { SIDE_COLOR } from "./VerificationSection";
import { ZoomBox } from "./ZoomBox";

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
  retryVideo: (side: Side) => void;
  onVideoTimeUpdate: (side: Side, api: ApiSide) => void;
  onVideoPlay: (side: Side) => void;
  onVideoPause: (side: Side) => void;
  onVideoEnded: (side: Side) => void;
  togglePlaySide: (side: Side) => void;
  /** 1 is normal speed. An arc lasts only a few frames, so slower helps. */
  speed: number;
}

/** The camera videos side by side, or one beside its OPMS photo, inside the dark stage. */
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
    retryVideo,
    onVideoTimeUpdate,
    onVideoPlay,
    onVideoPause,
    onVideoEnded,
    togglePlaySide,
    speed,
  } = props;

  const single = visibleSides.length === 1;
  const photoOf = (side: Side) => {
    const asset = side === "L" ? event.assets.left_jpg : event.assets.right_jpg;
    return asset.exists && !asset.is_zero_byte ? mediaUrl(asset.path) : "";
  };
  const photo = single ? photoOf(visibleSides[0]) : "";

  useEffect(() => {
    for (const el of [leftRef.current, rightRef.current]) {
      if (!el) continue;
      // Loading a video goes back to the default speed, so that is set too.
      el.defaultPlaybackRate = speed;
      el.playbackRate = speed;
    }
  }, [speed, event.event_id, visibleSides.length, visibleSides[0], leftRef, rightRef]);

  const fullScreen = (el: HTMLElement | null | undefined) => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void el?.requestFullscreen();
  };

  const renderSide = (side: Side) => {
    const api: ApiSide = side === "L" ? "left" : "right";
    const playable = isSidePlayable(side);
    const url = mediaUrl(playbackMp4ForSide(event, side)) || "";
    const ref = side === "L" ? leftRef : rightRef;
    const active = !single && activeSide === side;

    return (
      <div
        key={side}
        className={`vf-video${single && !photo ? " vf-video-single" : ""}${active ? " vf-video-active" : ""}`}
        ref={(el) => {
          if (videoWrapRefs.current) videoWrapRefs.current[side] = el;
        }}
        onClick={() => {
          activeSideRef.current = side;
          setActiveSide(side);
        }}
      >
        {playable ? (
          <ZoomBox
            key={`${event.event_id}-${side}`}
            tools={
              <>
                <button
                  type="button"
                  className="vf-icon-btn"
                  aria-label={sidePlaying[side] ? "Pause this camera" : "Play this camera"}
                  onClick={() => togglePlaySide(side)}
                >
                  {sidePlaying[side] ? <PauseOutlined /> : <CaretRightOutlined />}
                </button>
                <button
                  type="button"
                  className="vf-icon-btn"
                  aria-label="Full screen"
                  onClick={() => fullScreen(videoWrapRefs.current?.[side])}
                >
                  <ExpandOutlined />
                </button>
              </>
            }
          >
            <video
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
              onEnded={() => onVideoEnded(side)}
            />
          </ZoomBox>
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
        {mediaErrors[side] && (
          <div className="vf-video-error">
            {mediaErrors[side]}
            <button type="button" onClick={() => retryVideo(side)}>
              Try again
            </button>
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="vf-stage-videos">
      {visibleSides.map(renderSide)}
      {photo && (
        <div className="vf-video vf-photo">
          <ZoomBox
            key={photo}
            tools={
              <button
                type="button"
                className="vf-icon-btn"
                aria-label="Full screen"
                onClick={(e) => fullScreen(e.currentTarget.closest<HTMLElement>(".vf-photo"))}
              >
                <ExpandOutlined />
              </button>
            }
          >
            <img src={photo} alt="The photo OPMS took of this alarm" draggable={false} />
          </ZoomBox>
          <div className="vf-video-badge">PHOTO</div>
        </div>
      )}
    </div>
  );
}
