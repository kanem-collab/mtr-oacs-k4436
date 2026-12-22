import { ZoomInOutlined, ZoomOutOutlined } from "@ant-design/icons";
import { useRef, useState, type ReactNode } from "react";

const MAX = 6;
const FIT = { scale: 1, x: 0, y: 0 };

/** Keeps the picture over the whole box. x and y are parts of the box's width and height. */
const clamp = (scale: number, x: number, y: number) => ({
  scale,
  x: Math.min(0, Math.max(1 - scale, x)),
  y: Math.min(0, Math.max(1 - scale, y)),
});

/**
 * A video or picture that can be enlarged: the buttons zoom on the middle, a double click on that
 * point (or back out), and dragging moves it. The box itself never changes size.
 */
export function ZoomBox({ children, tools }: { children: ReactNode; tools?: ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number } | null>(null);
  const [zoom, setZoom] = useState(FIT);
  const zoomed = zoom.scale > 1;

  const zoomTo = (next: number, px = 0.5, py = 0.5) =>
    setZoom((z) => {
      const scale = Math.min(MAX, Math.max(1, next));
      const k = scale / z.scale;
      return clamp(scale, px - (px - z.x) * k, py - (py - z.y) * k);
    });

  return (
    <>
      <div
        ref={box}
        className={`vf-zoom${zoomed ? " vf-zoomed" : ""}`}
        onDoubleClick={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          if (zoomed) setZoom(FIT);
          else zoomTo(3, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height);
        }}
        onPointerDown={(e) => {
          if (!zoomed || e.button !== 0) return;
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = { x: e.clientX, y: e.clientY };
        }}
        onPointerMove={(e) => {
          const from = drag.current;
          const r = box.current?.getBoundingClientRect();
          if (!from || !r) return;
          const dx = (e.clientX - from.x) / r.width;
          const dy = (e.clientY - from.y) / r.height;
          drag.current = { x: e.clientX, y: e.clientY };
          setZoom((z) => clamp(z.scale, z.x + dx, z.y + dy));
        }}
        onPointerUp={() => (drag.current = null)}
        onPointerCancel={() => (drag.current = null)}
      >
        <div
          className="vf-zoom-inner"
          style={{ transform: `translate(${zoom.x * 100}%, ${zoom.y * 100}%) scale(${zoom.scale})` }}
        >
          {children}
        </div>
      </div>
      <div className="vf-video-tools" onClick={(e) => e.stopPropagation()}>
        {zoomed && (
          <button type="button" className="vf-icon-btn" aria-label="Zoom out" onClick={() => zoomTo(zoom.scale / 1.5)}>
            <ZoomOutOutlined />
          </button>
        )}
        <button
          type="button"
          className="vf-icon-btn"
          aria-label="Zoom in"
          title="Zoom in (or double-click the picture)"
          disabled={zoom.scale >= MAX}
          onClick={() => zoomTo(zoom.scale * 1.5)}
        >
          <ZoomInOutlined />
        </button>
        {tools}
      </div>
    </>
  );
}
