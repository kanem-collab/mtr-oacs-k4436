import { Card, Tooltip } from "antd";
import { useRef } from "react";
import { CLASSES, cls, type Det, type UiSide as Side } from "./mapEventToDetections";
import { fmtTimelineMs, ganttTickTimes, pctOfDuration } from "./fmt";
import { attachBarDrag, attachEdgeDrag } from "./ganttDrag";
import { VERIFICATION_COL_GAP, VERIFICATION_LABEL_COL } from "./verificationConstants";

export interface VerificationDetectionsGanttProps {
  dark: boolean;
  ganttDurMs: number;
  visibleSides: Side[];
  all: Det[];
  sideTime: Record<Side, number>;
  selectedId: string | null;
  onSelectDet: (id: string) => void;
  setStaged: React.Dispatch<React.SetStateAction<Det[]>>;
  setDetections: React.Dispatch<React.SetStateAction<Det[]>>;
}

export function VerificationDetectionsGantt(props: VerificationDetectionsGanttProps) {
  const {
    dark,
    ganttDurMs,
    visibleSides,
    all,
    sideTime,
    selectedId,
    onSelectDet,
    setStaged,
    setDetections,
  } = props;

  const suppressClickRef = useRef<string | null>(null);
  const pctGantt = (ms: number) => pctOfDuration(ms, ganttDurMs);
  const ticks = ganttTickTimes(ganttDurMs);

  return (
    <Card size="small" title="All detections" style={{ marginBottom: 12 }}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: `${VERIFICATION_LABEL_COL}px 1fr`,
          columnGap: VERIFICATION_COL_GAP,
        }}
      >
        <div>
          {CLASSES.map((c) => (
            <div
              key={c.id}
              style={{
                height: 44,
                display: "flex",
                alignItems: "center",
                gap: 8,
                fontSize: 12,
                fontWeight: 600,
                borderBottom: `1px solid ${dark ? "#262626" : "#f0f0f0"}`,
              }}
            >
              <span style={{ width: 8, height: 8, borderRadius: 2, background: c.color, flex: "none" }} />
              <span>{c.name}</span>
            </div>
          ))}
        </div>
        <div style={{ position: "relative" }}>
          {ticks.map((ms) => (
            <div
              key={ms}
              style={{
                position: "absolute",
                top: 0,
                bottom: 16,
                left: pctGantt(ms),
                width: 1,
                background: dark ? "#262626" : "#f0f0f0",
              }}
            />
          ))}
          {CLASSES.map((c) => (
            <div
              key={c.id}
              style={{
                position: "relative",
                height: 44,
                borderBottom: `1px solid ${dark ? "#262626" : "#f0f0f0"}`,
              }}
            >
              {visibleSides.map((side) => (
                <div
                  key={side}
                  className="vp-lane"
                  style={{
                    position: "relative",
                    height: visibleSides.length === 2 ? "50%" : "100%",
                    background: side === "L" ? "rgba(255, 77, 79, 0.2)" : "rgba(82, 196, 26, 0.2)",
                  }}
                >
                  <span style={{ position: "absolute", left: 2, top: 1, fontSize: 8.5, color: "#b8b8b8" }}>
                    {side}
                  </span>
                  {all
                    .filter((d) => d.classId === c.id && d.side === side)
                    .map((d) => (
                      <Tooltip
                        key={d.id}
                        title={`${cls(d.classId).name} · ${d.side} · ${fmtTimelineMs(d.start)}–${fmtTimelineMs(d.end)} (${Math.round(d.end - d.start)} ms)`}
                      >
                        <div
                          onMouseDown={
                            d.kind === "staged"
                              ? attachBarDrag(d, ganttDurMs, setStaged, setDetections, suppressClickRef)
                              : d.kind === "ai"
                                ? attachBarDrag(d, ganttDurMs, setStaged, setDetections, suppressClickRef)
                                : undefined
                          }
                          onClick={() => {
                            if (d.kind === "staged" && suppressClickRef.current === d.id) {
                              suppressClickRef.current = null;
                              return;
                            }
                            onSelectDet(d.id);
                          }}
                          className={`vp-bar vp-bar-${d.kind}${d.id === selectedId ? " vp-bar-selected" : ""}`}
                          style={{
                            left: pctGantt(d.start),
                            width: pctGantt(d.end - d.start),
                            top: visibleSides.length === 2 ? 3 : 6,
                            height: visibleSides.length === 2 ? "calc(100% - 6px)" : "calc(100% - 12px)",
                            backgroundColor: d.kind === "staged" ? "transparent" : c.color,
                            color: d.kind === "staged" ? c.color : undefined,
                          }}
                        >
                          <span className="vp-bar-tag">{d.side}</span>
                          {d.verdict === "correct" && (
                            <span className="vp-verdict" style={{ color: "#389e0d" }}>
                              ✓{d.vlm === "notholds" ? "⚠" : ""}
                            </span>
                          )}
                          {d.verdict === "incorrect" && (
                            <span className="vp-verdict" style={{ color: "#cf1322" }}>
                              {d.pendingSync ? "⟳ LS" : `LS #${d.lsTaskId}`}
                            </span>
                          )}
                          {d.kind === "staged" && (
                            <>
                              <span
                                className="vp-handle vp-handle-left"
                                onMouseDown={attachEdgeDrag(d, ganttDurMs, setStaged)(true)}
                              />
                              <span
                                className="vp-handle vp-handle-right"
                                onMouseDown={attachEdgeDrag(d, ganttDurMs, setStaged)(false)}
                              />
                            </>
                          )}
                        </div>
                      </Tooltip>
                    ))}
                </div>
              ))}
            </div>
          ))}
          {visibleSides.map((side) => (
            <div
              key={side}
              style={{
                position: "absolute",
                top: 0,
                bottom: 16,
                left: pctGantt(sideTime[side]),
                width: side === "R" ? 0 : 2,
                borderLeft: side === "R" ? "2px dashed #52c41a" : undefined,
                background: side === "L" ? "#ff4d4f" : undefined,
                opacity: 0.55,
                pointerEvents: "none",
                zIndex: 5,
              }}
            />
          ))}
          <div style={{ position: "relative", height: 16 }}>
            {ticks.map((ms) => (
              <span
                key={ms}
                style={{
                  position: "absolute",
                  left: pctGantt(ms),
                  transform: "translateX(-50%)",
                  fontSize: 10,
                  color: "#999",
                }}
              >
                {(ms / 1000).toFixed(ms % 1000 === 0 ? 0 : 1)}s
              </span>
            ))}
          </div>
        </div>
      </div>
    </Card>
  );
}