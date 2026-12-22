import { Tooltip } from "antd";
import { useRef } from "react";
import { CLASSES, cls, type Det, type UiSide as Side } from "./mapEventToDetections";
import { fmtTimelineMs, ganttTickTimes, pctOfDuration } from "./fmt";
import { attachBarDrag, attachEdgeDrag } from "./ganttDrag";
import { VERIFICATION_COL_GAP, VERIFICATION_LABEL_COL } from "./verificationConstants";
import { SIDE_COLOR } from "./VerificationSection";

export interface VerificationDetectionsGanttProps {
  /** False where detection cannot run, so an empty row would only puzzle: just the axis is shown. */
  showEmpty?: boolean;
  ganttDurMs: number;
  visibleSides: Side[];
  all: Det[];
  sideTime: Record<Side, number>;
  selectedId: string | null;
  onSelectDet: (id: string) => void;
  setStaged: React.Dispatch<React.SetStateAction<Det[]>>;
  setDetections: React.Dispatch<React.SetStateAction<Det[]>>;
}

/**
 * The bottom of the timeline card: a row per class that has something on it (AI detections,
 * saved labels, labels not saved yet), on the same time axis as the camera tracks, and the axis.
 */
export function VerificationDetectionsGantt(props: VerificationDetectionsGanttProps) {
  const { ganttDurMs, visibleSides, all, sideTime, selectedId, onSelectDet, setStaged, setDetections, showEmpty = true } = props;

  const suppressClickRef = useRef<string | null>(null);
  const pctGantt = (ms: number) => pctOfDuration(ms, ganttDurMs);
  const ticks = ganttTickTimes(ganttDurMs);
  const shown = all.filter((d) => visibleSides.includes(d.side));
  const rows = CLASSES.filter((c) => shown.some((d) => d.classId === c.id));
  const grid = { display: "grid", gridTemplateColumns: `${VERIFICATION_LABEL_COL}px 1fr`, columnGap: VERIFICATION_COL_GAP };

  return (
    <>
      {rows.length === 0 ? (
        showEmpty && (
          <div style={grid}>
            <div />
            <div className="vf-gantt-none">No detections yet.</div>
          </div>
        )
      ) : (
        <div style={{ ...grid, marginTop: 4 }}>
          <div className="vf-class-col">
            {rows.map((c) => (
              <div key={c.id} className="vf-class-label">
                <span className="vf-swatch" style={{ background: c.color }} />
                <span style={{ overflow: "hidden", textOverflow: "ellipsis" }}>{c.name}</span>
              </div>
            ))}
          </div>
          <div style={{ position: "relative" }} className="vf-class-col">
            {ticks.map((ms) => (
              <div key={ms} className="vf-tick" style={{ left: pctGantt(ms) }} />
            ))}
            {rows.map((c) => (
              <div key={c.id} className="vf-class-row">
                {visibleSides.map((side) => (
                  <div key={side} className="vf-sublane vp-lane" style={{ height: visibleSides.length === 2 ? "50%" : "100%" }}>
                    {all
                      .filter((d) => d.classId === c.id && d.side === side)
                      .map((d) => (
                        <Tooltip
                          key={d.id}
                          title={`${cls(d.classId).name} · ${d.side === "L" ? "left" : "right"} camera · ${fmtTimelineMs(d.start)}–${fmtTimelineMs(d.end)} (${Math.round(d.end - d.start)} ms)`}
                        >
                          <div
                            onMouseDown={
                              d.kind === "staged" || d.kind === "ai"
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
                              top: visibleSides.length === 2 ? 2 : 5,
                              height: visibleSides.length === 2 ? "calc(100% - 4px)" : "calc(100% - 10px)",
                              backgroundColor: d.kind === "staged" ? "transparent" : c.color,
                              color: d.kind === "staged" ? c.color : undefined,
                            }}
                          >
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
                                <span className="vp-handle vp-handle-left" onMouseDown={attachEdgeDrag(d, ganttDurMs, setStaged)(true)} />
                                <span className="vp-handle vp-handle-right" onMouseDown={attachEdgeDrag(d, ganttDurMs, setStaged)(false)} />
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
                className="vf-playhead"
                style={{
                  top: 0,
                  bottom: 0,
                  left: pctGantt(sideTime[side]),
                  background: side === "L" ? SIDE_COLOR.L : undefined,
                  borderLeft: side === "R" ? `2px dashed ${SIDE_COLOR.R}` : undefined,
                  width: side === "R" ? 0 : 2,
                  opacity: 0.6,
                }}
              />
            ))}
          </div>
        </div>
      )}
      <div style={grid}>
        <div />
        <div className="vf-ruler">
          {ticks.map((ms) => (
            <span key={ms} style={{ left: pctGantt(ms) }}>
              {(ms / 1000).toFixed(ms % 1000 === 0 ? 0 : 1)}s
            </span>
          ))}
        </div>
      </div>
    </>
  );
}
