import { theme } from "antd";
import { useLayoutEffect, useRef, useState } from "react";
import "./pageLoader.css";

/**
 * A whole page that is still loading: a pantograph running along its contact wire, sparking where
 * the two touch. It sits in the middle of the screen's height, and of the page's width beside the
 * menu, whatever stands above it on the page.
 */
export function PageLoader({ label = "Loading…" }: { label?: string }) {
  const { token } = theme.useToken();
  const slot = useRef<HTMLDivElement>(null);
  const [across, setAcross] = useState({ left: 0, width: window.innerWidth });
  useLayoutEffect(() => {
    const el = slot.current;
    if (!el) return;
    const measure = () => {
      const { left, width } = el.getBoundingClientRect();
      setAcross({ left, width });
    };
    measure();
    // Fires when the window is resized and when the menu is collapsed or opened.
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  return (
    <div ref={slot} style={{ width: "100%" }}>
      <div className="pl" role="status" style={{ ...across, color: token.colorPrimary }}>
        <svg className="pl-art" viewBox="0 0 200 48" width="260" height="62" aria-hidden="true">
          <path className="pl-wire" d="M0 10H200" />
          <g className="pl-run">
            <path d="M-13 13q3 -3 6 -2h14q3 -1 6 2" />
            <path d="M0 12L-9 27L2 40" />
            <path d="M-10 43H12" />
            <path className="pl-spark" d="M0 2v5M-7 4l4 4M7 4l-4 4" />
          </g>
        </svg>
        <span style={{ color: token.colorTextSecondary }}>{label}</span>
      </div>
    </div>
  );
}
