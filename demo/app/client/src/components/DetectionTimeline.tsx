import { Tag, Typography } from "antd";
import type { EquipmentDetectionSegment } from "../api";
import { fmtMs } from "../constants";

type Side = "left" | "right";

interface Props {
  durationsMs: Record<Side, number>;
  currentMs: Record<Side, number>;
  segments: EquipmentDetectionSegment[];
  dark?: boolean;
  onSeek: (side: Side, ms: number) => void;
}

export function DetectionTimeline({ durationsMs, currentMs, segments, dark, onSeek }: Props) {
  const sides: Side[] = ["left", "right"];
  const pct = (side: Side, ms: number) =>
    `${(ms / Math.max(1, durationsMs[side])) * 100}%`;

  return (
    <div className="detection-timeline">
      {sides.map((side) => {
        const sideSegments = segments.filter((s) => s.side === side);
        const sideMs = currentMs[side];
        return (
          <div key={side} className="detection-row">
            <div className="detection-label">
              <Tag color={side === "left" ? "cyan" : "purple"}>{side}</Tag>
            </div>
            <div className={dark ? "detection-rail detection-rail-dark" : "detection-rail"}>
              {sideSegments.length === 0 && (
                <Typography.Text type="secondary" className="detection-empty">
                  No smoothed range
                </Typography.Text>
              )}
              {sideSegments.map((seg, i) => {
                const active = sideMs >= seg.start_ms && sideMs <= seg.end_ms;
                return (
                  <button
                    key={`${side}-${seg.start_ms}-${i}`}
                    type="button"
                    className={active ? "detection-segment active" : "detection-segment"}
                    style={{
                      left: pct(side, seg.start_ms),
                      width: pct(side, Math.max(40, seg.end_ms - seg.start_ms)),
                    }}
                    title={`${seg.class_name} ${fmtMs(seg.start_ms)}-${fmtMs(seg.end_ms)} (${(
                      seg.max_confidence * 100
                    ).toFixed(0)}%)`}
                    onClick={() => onSeek(side, seg.start_ms)}
                  />
                );
              })}
              <div className="detection-playhead" style={{ left: pct(side, sideMs) }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}
