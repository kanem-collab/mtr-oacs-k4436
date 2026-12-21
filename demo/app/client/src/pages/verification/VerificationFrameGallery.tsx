import { PlayCircleFilled } from "@ant-design/icons";
import { Card, Tooltip, Typography } from "antd";
import type { Det, UiSide as Side } from "./mapEventToDetections";
import { fmtTimelineMs } from "./fmt";

export interface GalleryItem {
  d: Det;
  f: number;
  ts: number;
  src: string;
}

export interface VerificationFrameGalleryProps {
  dark: boolean;
  visibleSides: Side[];
  items: GalleryItem[];
  /** Where each camera's playhead is now, so the frame you are on can be marked. */
  sideTime: Record<Side, number>;
  onSelectAt: (detId: string, timelineMs: number) => void;
}

const SIDE_NAME: Record<Side, string> = { L: "Left camera", R: "Right camera" };
// Same colours as the LEFT / RIGHT labels on the timeline, so the two read as one thing.
const SIDE_DOT: Record<Side, string> = { L: "#ef4444", R: "#52c41a" };

/** Frames where the model found a spark. Clicking one jumps the video and timeline to that moment. */
export function VerificationFrameGallery(props: VerificationFrameGalleryProps) {
  const { dark, visibleSides, items, sideTime, onSelectAt } = props;

  return (
    <Card
      size="small"
      title="Detected frames"
      extra={
        <Typography.Text type="secondary" style={{ fontSize: 12.5 }}>
          Click a frame to jump to it in the video
        </Typography.Text>
      }
      style={{ marginBottom: 12 }}
    >
      <style>{`
        .dframe { position: relative; width: 168px; cursor: pointer; }
        .dframe-img { position: relative; height: 94px; border-radius: 8px; overflow: hidden; border: 2px solid transparent; transition: transform .15s, box-shadow .15s, border-color .15s; }
        .dframe:hover .dframe-img { transform: translateY(-2px); box-shadow: 0 6px 16px rgba(0,0,0,.18); border-color: #1677ff; }
        .dframe-play { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; background: rgba(0,0,0,.28); color: #fff; font-size: 30px; opacity: 0; transition: opacity .15s; }
        .dframe:hover .dframe-play { opacity: 1; }
        .dframe-now .dframe-img { border-color: #1677ff; box-shadow: 0 0 0 3px rgba(22,119,255,.25); }
      `}</style>
      <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
        {visibleSides.map((side) => {
          const mine = items.filter(({ d }) => d.side === side);
          return (
            <div key={side}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
                <span style={{ width: 9, height: 9, borderRadius: "50%", background: SIDE_DOT[side] }} />
                <Typography.Text strong style={{ fontSize: 13.5 }}>
                  {SIDE_NAME[side]}
                </Typography.Text>
                <Typography.Text type="secondary" style={{ fontSize: 12.5 }}>
                  {mine.length === 0 ? "" : `${mine.length} ${mine.length === 1 ? "frame" : "frames"}`}
                </Typography.Text>
              </div>
              {mine.length === 0 ? (
                <div
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    justifyContent: "center",
                    gap: 2,
                    height: 84,
                    borderRadius: 8,
                    border: `1px dashed ${dark ? "#434343" : "#d9d9d9"}`,
                    color: "#8c8c8c",
                    textAlign: "center",
                    padding: "0 12px",
                  }}
                >
                  <span style={{ fontSize: 13, fontWeight: 500 }}>No frames to show</span>
                  <span style={{ fontSize: 12 }}>Shown once a spark is detected on this camera.</span>
                </div>
              ) : (
                <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
                  {mine.map(({ d, f, ts, src }) => {
                    const now = Math.abs((sideTime[side] ?? -1e9) - ts) < 60;
                    return (
                      <Tooltip key={`${d.id}-${f}`} title={`Jump to ${fmtTimelineMs(ts)}`}>
                        <div
                          className={`dframe${now ? " dframe-now" : ""}`}
                          role="button"
                          tabIndex={0}
                          onClick={() => onSelectAt(d.id, ts)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter" || e.key === " ") onSelectAt(d.id, ts);
                          }}
                        >
                          <div className="dframe-img">
                            <img
                              src={src}
                              alt={`Frame ${f}`}
                              style={{ display: "block", width: "100%", height: "100%", objectFit: "cover" }}
                            />
                            <div className="dframe-play">
                              <PlayCircleFilled />
                            </div>
                            <span
                              style={{
                                position: "absolute",
                                left: 6,
                                bottom: 6,
                                padding: "1px 7px",
                                borderRadius: 6,
                                background: "rgba(0,0,0,.65)",
                                color: "#fff",
                                fontSize: 11.5,
                                fontVariantNumeric: "tabular-nums",
                              }}
                            >
                              {fmtTimelineMs(ts)}
                            </span>
                            {now && (
                              <span
                                style={{
                                  position: "absolute",
                                  right: 6,
                                  top: 6,
                                  padding: "1px 7px",
                                  borderRadius: 6,
                                  background: "#1677ff",
                                  color: "#fff",
                                  fontSize: 11,
                                  fontWeight: 600,
                                }}
                              >
                                Now
                              </span>
                            )}
                          </div>
                          <div style={{ fontSize: 12, color: "#8c8c8c", marginTop: 4 }}>Frame {f}</div>
                        </div>
                      </Tooltip>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </Card>
  );
}
