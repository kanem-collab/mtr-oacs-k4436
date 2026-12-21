import { Card, Switch, Tooltip, Typography } from "antd";
import { useRef, useState } from "react";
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
  // Most classes have nothing in them, so only the ones with detections are drawn unless you ask for all.
  const [showAll, setShowAll] = useState(false);
  const usedClassIds = new Set(all.map((d) => d.classId));
  const rows = showAll ? CLASSES : CLASSES.filter((c) => usedClassIds.has(c.id));
  // One camera needs only one lane, so its rows are short; both cameras stack two lanes and need more height.
  const rowH = visibleSides.length === 2 ? 56 : 32;
  const pctGantt = (ms: number) => pctOfDuration(ms, ganttDurMs);
  const ticks = ganttTickTimes(ganttDurMs);

  return (
    <Card
      size="small"
      title="All detections"
      style={{ marginBottom: 12 }}
      extra={
        <label style={{ display: "inline-flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
          <Typography.Text type="secondary" style={{ fontSize: 12.5 }}>
            Show all classes
          </Typography.Text>
          <Switch size="small" checked={showAll} onChange={setShowAll} />
        </label>
      }
    >
      {rows.length === 0 && (
        <div style={{ textAlign: "center", padding: "18px 0", color: "#8c8c8c", fontSize: 13 }}>
          No detections yet. Turn on "Show all classes" to see every class.
        </div>
      )}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: `${VERIFICATION_LABEL_COL}px 1fr`,
          columnGap: VERIFICATION_COL_GAP,
        }}
      >
        <div>
          {rows.map((c) => (
            <div
              key={c.id}
              style={{
                height: rowH,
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
          {rows.map((c) => (
            <div
              key={c.id}
              style={{
                position: "relative",
                height: rowH,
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
                    background: side === "L" ? "rgba(255, 77, 79, 0.08)" : "rgba(82, 196, 26, 0.08)",
                  }}
                >
                  {all
                    .filter((d) => d.classId === c.id && d.side === side)
                    .map((d) => (
                      <Tooltip
                        key={d.id}
                        title={`${cls(d.classId).name} · ${d.side === "L" ? "Left" : "Right"} camera · ${fmtTimelineMs(d.start)}–${fmtTimelineMs(d.end)} (${Math.round(d.end - d.start)} ms)${
                          d.kind === "staged"
                            ? " · draft bar, not saved yet"
                            : d.kind === "human"
                              ? " · bar you drew and saved"
                              : d.verdict === "correct"
                                ? " · marked correct"
                                : d.verdict === "incorrect"
                                  ? ` · marked incorrect${d.lsTaskId ? `, sent to Label Studio #${d.lsTaskId}` : ", waiting to sync"}`
                                  : " · AI detection, waiting for your Correct or Incorrect"
                        }`}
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
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "4px 18px",
          marginTop: 10,
          paddingTop: 10,
          borderTop: `1px solid ${dark ? "#262626" : "#f0f0f0"}`,
          fontSize: 12,
          color: "#8c8c8c",
        }}
      >
        <span><b style={{ color: "#d9363e" }}>L</b> Left camera</span>
        <span><b style={{ color: "#389e0d" }}>R</b> Right camera</span>
        <span><b style={{ color: "#389e0d" }}>✓</b> Marked correct</span>
        <span><b style={{ color: "#cf1322" }}>LS</b> Marked incorrect, sent to Label Studio</span>
      </div>
    </Card>
  );
}