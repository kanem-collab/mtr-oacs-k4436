import { PictureOutlined } from "@ant-design/icons";
import type { Det, UiSide as Side } from "./mapEventToDetections";
import { cls } from "./mapEventToDetections";
import { fmtTimelineMs } from "./fmt";
import { Section, SIDE_COLOR } from "./VerificationSection";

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

/** The annotated frames the AI saved for its detections; clicking one jumps to it. */
export function VerificationFrameGallery(props: VerificationFrameGalleryProps) {
  const { visibleSides, items, onSelectAt } = props;
  const shown = items.filter(({ d }) => visibleSides.includes(d.side));

  return (
    <Section title="Detected frames" count={shown.length}>
      {shown.length === 0 ? (
        <div className="vf-empty-line">
          <PictureOutlined />
          Frames the AI annotates appear here after spark detection runs.
        </div>
      ) : (
        <div className="vf-frames">
          {shown.map(({ d, f, ts, src }) => (
            <button
              key={`${d.id}-${f}`}
              type="button"
              className="vf-frame"
              onClick={() => onSelectAt(d.id, ts)}
              title={`${cls(d.classId).name} · frame ${f}`}
            >
              <img src={src} alt={`Frame ${f}`} loading="lazy" />
              <div className="vf-frame-meta">
                <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <span className="vf-side-dot" style={{ background: SIDE_COLOR[d.side] }} />
                  Frame {f}
                </span>
                <span>{fmtTimelineMs(ts)}</span>
              </div>
            </button>
          ))}
        </div>
      )}
    </Section>
  );
}
