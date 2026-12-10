import { Card, Typography } from "antd";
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
  onSelectAt: (detId: string, timelineMs: number) => void;
}

export function VerificationFrameGallery(props: VerificationFrameGalleryProps) {
  const { dark, visibleSides, items, onSelectAt } = props;

  return (
    <Card size="small" title="Detected frames" style={{ marginBottom: 12 }}>
      <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
        {(["L", "R"] as const).map((side) => (
          <div
            key={side}
            style={{
              flex: "1 1 0",
              minWidth: 160,
              display: visibleSides.includes(side) ? "block" : "none",
              borderLeft: side === "R" ? `1px solid ${dark ? "#303030" : "#e8e8e8"}` : undefined,
              paddingLeft: side === "R" ? 16 : 0,
            }}
          >
            <Typography.Text strong style={{ fontSize: 12, display: "block", marginBottom: 6 }}>
              {side === "L" ? "LEFT" : "RIGHT"}
            </Typography.Text>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {items
                .filter(({ d }) => d.side === side)
                .map(({ d, f, ts, src }) => (
                  <div
                    key={`${d.id}-${f}`}
                    style={{ width: 148, cursor: "pointer" }}
                    onClick={() => onSelectAt(d.id, ts)}
                  >
                    <img
                      src={src}
                      alt={`Frame ${f}`}
                      height={84}
                      style={{ borderRadius: 6, display: "block", width: "100%", objectFit: "cover" }}
                    />
                    <div
                      style={{
                        fontSize: 10,
                        color: "#8c8c8c",
                        display: "flex",
                        justifyContent: "space-between",
                        marginTop: 2,
                      }}
                    >
                      <span>Frame {f}</span>
                      <span>{fmtTimelineMs(ts)}</span>
                    </div>
                  </div>
                ))}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}