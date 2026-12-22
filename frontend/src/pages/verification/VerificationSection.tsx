import type { ReactNode } from "react";

/** One card of the verification page: a titled head, a body and an optional footer. */
export function Section({
  title,
  count,
  hint,
  extra,
  footer,
  bodyStyle,
  children,
}: {
  title: ReactNode;
  count?: number;
  hint?: ReactNode;
  extra?: ReactNode;
  footer?: ReactNode;
  bodyStyle?: React.CSSProperties;
  children: ReactNode;
}) {
  return (
    <section className="vf-section">
      <header className="vf-section-head">
        <h2 className="vf-section-title">
          {title}
          {count !== undefined && <span className="vf-count">{count}</span>}
        </h2>
        {hint && <span className="vf-section-hint">{hint}</span>}
        {extra}
      </header>
      <div className="vf-section-body" style={bodyStyle}>
        {children}
      </div>
      {footer && <footer className="vf-section-foot">{footer}</footer>}
    </section>
  );
}

/** A soft, tinted label. */
export function Pill({ color, dot = false, children }: { color: string; dot?: boolean; children: ReactNode }) {
  return (
    <span className="vf-pill" style={{ color, background: `${color}14`, borderColor: `${color}33` }}>
      {dot && <span className="vf-pill-dot" />}
      {children}
    </span>
  );
}

/** Each camera's colour, as used by its playhead and timeline. */
export const SIDE_COLOR = { L: "#f5222d", R: "#389e0d" } as const;
export const SIDE_NAME = { L: "Left camera", R: "Right camera" } as const;
