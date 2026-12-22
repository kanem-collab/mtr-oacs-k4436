import {
  CheckOutlined,
  CloseOutlined,
  ExpandOutlined,
  LinkOutlined,
  PlayCircleFilled,
  PauseCircleFilled,
  RetweetOutlined,
  StepBackwardOutlined,
  StepForwardOutlined,
  ThunderboltFilled,
  InfoCircleOutlined,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import {
  Alert,
  App,
  Button,
  Card,
  Col,
  Descriptions,
  Divider,
  Image,
  Modal,
  Row,
  Segmented,
  Select,
  Space,
  Tag,
  Tooltip,
  Typography,
} from "antd";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { crumbs } from "../components/PageCrumbs";
import { useThemeMode } from "../main";

/**
 * FROZEN v5 UI mockup — simulated data only.
 *
 * DO NOT DELETE OR OVERWRITE unless the product owner explicitly asks.
 * Live verification with real APIs: `Verification.tsx`
 * Spec: docs/ai/demo-flow/verification-page-mockup.md
 */

const DUR_MS = 6000;
const FPS = 25;
const FRAME_MS = 1000 / FPS;
const LABEL_COL = 168;
const COL_GAP = 8;

interface Cls {
  id: string;
  name: string;
  color: string;
  spark: boolean;
}

const CLASSES: Cls[] = [
  { id: "normal", name: "Normal spark", color: "#FFC107", spark: true },
  { id: "spark", name: "Spark", color: "#FF9800", spark: true },
  { id: "excessive", name: "Excessive spark", color: "#F44336", spark: true },
  { id: "yellow", name: "Yellow flame", color: "#FFEB3B", spark: true },
  { id: "si", name: "Section insulator", color: "#9C27B0", spark: false },
  { id: "overlap", name: "Overlap", color: "#3F51B5", spark: false },
  { id: "neutral", name: "Neutral section / phase break", color: "#2196F3", spark: false },
  { id: "false", name: "False detection", color: "#5D4037", spark: false },
];
const cls = (id: string) => CLASSES.find((c) => c.id === id)!;

type Kind = "ai" | "human" | "staged";
type Side = "L" | "R";
type LaneFilter = "both" | "L" | "R";

interface Det {
  id: string;
  kind: Kind;
  classId: string;
  side: Side;
  start: number;
  end: number;
  baseConf?: number;
  tierConf?: number;
  peakTs?: number;
  frames?: number[];
  verdict: null | "correct" | "incorrect";
  lsTaskId: number | null;
  pendingSync: boolean;
  vlm: null | "holds" | "notholds";
  annotated: boolean;
}

let uid = 1;
const mk = (o: Partial<Det> & Pick<Det, "kind" | "classId" | "side" | "start" | "end">): Det => ({
  id: "d" + uid++,
  verdict: null,
  lsTaskId: null,
  pendingSync: false,
  vlm: null,
  annotated: false,
  ...o,
});

const INITIAL: Det[] = [
  mk({ kind: "ai", classId: "excessive", side: "L", start: 2280, end: 2520, baseConf: 0.65, tierConf: 0.97, peakTs: 2280, frames: [57, 58, 59, 60, 61, 62, 63] }),
  mk({ kind: "ai", classId: "normal", side: "R", start: 3100, end: 3400, baseConf: 0.52, tierConf: 0.81, peakTs: 3200, frames: [78, 80, 82, 85] }),
  mk({ kind: "ai", classId: "si", side: "L", start: 1000, end: 2500, baseConf: 0.71, peakTs: 1600, frames: [40] }),
  mk({ kind: "ai", classId: "neutral", side: "R", start: 2200, end: 3100, baseConf: 0.78, peakTs: 2600, frames: [65] }),
  mk({ kind: "human", classId: "excessive", side: "L", start: 2280, end: 2600, lsTaskId: 23809 }),
];

const LEGACY_GHOSTS = [{ start: 2400, end: 2900 }];

const EQ_BOXES: Record<string, { nx: number; ny: number; nw: number; nh: number; label: string; neutral?: boolean }> = {
  si: { nx: 0.3, ny: 0.18, nw: 0.17, nh: 0.17, label: "Section insulator" },
  neutral: { nx: 0.5, ny: 0.16, nw: 0.25, nh: 0.18, label: "Neutral section / phase break", neutral: true },
};

const VLM_VERDICTS: Record<string, "holds" | "notholds"> = {
  d1: "holds",
  d2: "notholds",
};
const VLM_EVIDENCE: Record<string, string> = {
  d1: "bright isolated arc at the contact point",
  d2: "no visible arc in segment; possible reflection",
};

const fmt = (ms: number) => {
  const s = Math.floor(ms / 1000);
  const cs = Math.floor((ms % 1000) / 10);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}.${String(cs).padStart(2, "0")}`;
};

/* ---------------- canvas scene painter (simulated footage) ---------------- */
function drawScene(
  ctx: CanvasRenderingContext2D,
  side: Side,
  t: number,
  sparkWindows: Array<{ start: number; end: number; side: Side }>,
) {
  const W = 640;
  const H = 360;
  const sky = ctx.createLinearGradient(0, 0, 0, H);
  sky.addColorStop(0, "#1c2b3a");
  sky.addColorStop(0.72, "#3d5875");
  sky.addColorStop(1, "#22303f");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = "#141e29";
  ctx.fillRect(0, 250, W, H - 250);
  for (let i = 0; i < 9; i++) {
    const bx = ((((i * 90 - t * 40) % 700) + 700) % 700) - 60;
    ctx.fillRect(bx, 228 + (i % 3) * 8, 55, 40 + (i % 4) * 12);
  }
  ctx.strokeStyle = "#0d141b";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(0, 96);
  ctx.quadraticCurveTo(W / 2, 118, W, 96);
  ctx.stroke();
  ctx.strokeStyle = "rgba(255,255,255,.28)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(0, 94);
  ctx.quadraticCurveTo(W / 2, 116, W, 94);
  ctx.stroke();
  const px = W - (((t / DUR_MS) * 140 + 140) % 260) + 60;
  ctx.strokeStyle = "#2b3a4a";
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.moveTo(px - 40, H);
  ctx.lineTo(px - 8, 130);
  ctx.lineTo(px + 8, 130);
  ctx.lineTo(px + 40, H);
  ctx.stroke();
  ctx.strokeStyle = "#39516b";
  ctx.lineWidth = 6;
  ctx.beginPath();
  ctx.moveTo(px - 34, 132);
  ctx.lineTo(px + 34, 132);
  ctx.stroke();
  const win = sparkWindows.find((w) => w.side === side && t >= w.start - 40 && t <= w.end + 40);
  if (win) {
    const prog = (t - win.start) / Math.max(1, win.end - win.start);
    const a = Math.sin(prog * Math.PI);
    const r = 26 + a * 22;
    const g = ctx.createRadialGradient(px, 122, 0, px, 122, r * 2);
    g.addColorStop(0, `rgba(255,255,240,${0.95 * a})`);
    g.addColorStop(0.35, `rgba(255,214,120,${0.8 * a})`);
    g.addColorStop(1, "rgba(255,120,40,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(px, 122, r * 2, 0, 7);
    ctx.fill();
    ctx.fillStyle = `rgba(255,255,255,${a})`;
    ctx.beginPath();
    ctx.arc(px, 122, 4 + a * 5, 0, 7);
    ctx.fill();
  }
  ctx.fillStyle = "rgba(0,0,0,.35)";
  ctx.fillRect(0, H - 16, W, 16);
  ctx.fillStyle = "rgba(255,255,255,.4)";
  ctx.font = "10px monospace";
  const overlay = `${side} · ${fmt(t)} · 25fps · simulated`;
  if (side === "R") {
    ctx.textAlign = "right";
    ctx.fillText(overlay, W - 8, H - 5);
    ctx.textAlign = "left";
  } else {
    ctx.fillText(overlay, 8, H - 5);
  }
}

/* render a burned-in detection frame to a data URL (width controls resolution; scene scaled to fit) */
function frameImage(
  d: Det,
  ts: number,
  sparkWindows: Array<{ start: number; end: number; side: Side }>,
  width = 384,
): string {
  const c = document.createElement("canvas");
  c.width = width;
  c.height = Math.round((width * 9) / 16);
  const x = c.getContext("2d")!;
  const s = width / 640;
  x.scale(s, s);
  drawScene(x, d.side, ts, sparkWindows);
  if (cls(d.classId).spark) {
    const nx = 0.56;
    const ny = 0.27;
    const nw = 0.17;
    const nh = 0.19;
    x.strokeStyle = d.classId === "excessive" ? "#ff6b6b" : "#FFC107";
    x.lineWidth = 2 / s;
    x.strokeRect(nx * 640, ny * 360, nw * 640, nh * 360);
    const label = `${cls(d.classId).name}${d.tierConf ? ` ${(d.tierConf * 100).toFixed(0)}%` : ""} · base ${(d.baseConf ? d.baseConf * 100 : 0).toFixed(0)}%`;
    x.font = "bold 10px sans-serif";
    x.fillStyle = "rgba(0,0,0,.78)";
    x.fillRect(nx * 640, ny * 360 - 14, x.measureText(label).width + 8, 12);
    x.fillStyle = "#fff";
    x.fillText(label, nx * 640 + 4, ny * 360 - 5);
  } else {
    const b = EQ_BOXES[d.classId];
    x.strokeStyle = b.neutral ? "#faad14" : "#52c41a";
    x.lineWidth = 2 / s;
    x.strokeRect(b.nx * 640, b.ny * 360, b.nw * 640, b.nh * 360);
    x.font = "bold 10px sans-serif";
    x.fillStyle = b.neutral ? "#faad14" : "#52c41a";
    x.fillText(cls(d.classId).name, b.nx * 640 + 2, b.ny * 360 - 3);
  }
  return c.toDataURL("image/jpeg", 0.92);
}

export function VerificationV5Mockup() {
  const { dark } = useThemeMode();
  const { message, modal } = App.useApp();

  const [sideTime, setSideTime] = useState<Record<Side, number>>({ L: 2280, R: 2280 });
  const [sidePlaying, setSidePlaying] = useState<Record<Side, boolean>>({ L: false, R: false });
  const [loop, setLoop] = useState(false);
  const [activeSide, setActiveSide] = useState<Side>("L");
  const [view, setView] = useState<LaneFilter>("both");
  const [selection, setSelection] = useState<{ start: number; end: number; side: Side } | null>(null);
  const [pickedClass, setPickedClass] = useState("excessive");
  const [detections, setDetections] = useState<Det[]>(INITIAL.map((d) => ({ ...d })));
  const [staged, setStaged] = useState<Det[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>("d1");
  const [inspFrameIdx, setInspFrameIdx] = useState(0);
  const [lsOnline, setLsOnline] = useState(true);
  const [vlmRun, setVlmRun] = useState(false);
  const nextTaskId = useRef(23811);

  const [clipOpen, setClipOpen] = useState(false);
  const [vlmOpen, setVlmOpen] = useState(false);

  const all = useMemo(() => [...detections, ...staged], [detections, staged]);
  const selected = useMemo(() => all.find((d) => d.id === selectedId) ?? null, [all, selectedId]);
  const sparkWindows = useMemo(
    () =>
      all
        .filter((d) => cls(d.classId).spark)
        .map((d) => ({ start: d.start, end: d.end, side: d.side })),
    [all],
  );

  const aiDets = useMemo(() => detections.filter((d) => d.kind === "ai"), [detections]);
  const eventVerified = aiDets.every((d) => d.verdict) && staged.length === 0;
  const derivedHumanLabel = useMemo(() => {
    const saved = detections.filter((d) => d.kind === "human");
    if (saved.some((d) => cls(d.classId).spark)) return "True Arc";
    if (saved.length) return "No Arc";
    return "Uncertain";
  }, [detections]);
  const lsJobs = useMemo(
    () => detections.filter((d) => d.lsTaskId || d.pendingSync || d.verdict === "incorrect"),
    [detections],
  );
  const visibleSides: Side[] = view === "both" ? ["L", "R"] : [view];

  /* inspector frame stepping for the selected AI detection */
  useEffect(() => {
    setInspFrameIdx(0);
  }, [selectedId]);
  const inspFrames = useMemo(() => {
    if (!selected) return [] as number[];
    if (selected.frames?.length) return selected.frames;
    return [Math.round((selected.peakTs ?? 0) / FRAME_MS)];
  }, [selected]);
  const inspFrame = inspFrames[Math.min(inspFrameIdx, Math.max(0, inspFrames.length - 1))];
  const inspFrameTs = (inspFrame ?? 0) * FRAME_MS;

  /* burned-in frame images are expensive (canvas → dataURL) — memoize */
  const galleryItems = useMemo(
    () =>
      detections
        .filter((d) => d.kind === "ai" && d.frames?.length)
        .flatMap((d) => {
          const fs = d.frames!;
          return [fs[0], fs[Math.floor(fs.length / 2)]].map((f) => ({ d, f, ts: f * FRAME_MS }));
        })
        .map(({ d, f, ts }) => ({ d, f, ts, src: frameImage(d, ts, sparkWindows) })),
    [detections, sparkWindows],
  );
  const inspImg = useMemo(
    () => (selected ? frameImage(selected, inspFrameTs, sparkWindows) : null),
    [selected, inspFrameTs, sparkWindows],
  );
  const inspImgPreview = useMemo(
    () => (selected ? frameImage(selected, inspFrameTs, sparkWindows, 1280) : null),
    [selected, inspFrameTs, sparkWindows],
  );

  /* playback loop — per-side, throttled to clip fps (25) to avoid 60fps full re-renders */
  const rafRef = useRef<number>(0);
  const lastRef = useRef<number>(0);
  const accRef = useRef<number>(0);
  const anyPlaying = sidePlaying.L || sidePlaying.R;
  useEffect(() => {
    if (!sidePlaying.L && !sidePlaying.R) return;
    lastRef.current = performance.now();
    accRef.current = 0;
    const tick = (now: number) => {
      const dt = now - lastRef.current;
      lastRef.current = now;
      accRef.current += dt;
      if (accRef.current >= FRAME_MS) {
        const step = accRef.current;
        accRef.current = 0;
        setSideTime((prev) => {
          const next = { ...prev };
          for (const s of ["L", "R"] as const) {
            if (!sidePlaying[s]) continue;
            let nt = prev[s] + step;
            if (nt >= DUR_MS) {
              if (loop) nt = nt % DUR_MS;
              else {
                setSidePlaying((p) => ({ ...p, [s]: false }));
                nt = DUR_MS;
              }
            }
            next[s] = nt;
          }
          return next;
        });
      }
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafRef.current);
  }, [sidePlaying, loop]);

  const eqFor = (side: Side) =>
    aiDets.filter(
      (d) => !cls(d.classId).spark && d.side === side && sideTime[side] >= d.start && sideTime[side] <= d.end,
    );

  const stepBoth = useCallback((dir: number) => {
    setSidePlaying({ L: false, R: false });
    setSideTime((prev) => ({
      L: Math.max(0, Math.min(DUR_MS, prev.L + dir * FRAME_MS)),
      R: Math.max(0, Math.min(DUR_MS, prev.R + dir * FRAME_MS)),
    }));
  }, []);

  /* video canvases */
  const leftCv = useRef<HTMLCanvasElement>(null);
  const rightCv = useRef<HTMLCanvasElement>(null);
  const videoWrapRefs = useRef<Record<Side, HTMLDivElement | null>>({ L: null, R: null });
  useEffect(() => {
    for (const [ref, side] of [[leftCv, "L"], [rightCv, "R"]] as const) {
      const cv = ref.current;
      if (!cv) continue;
      drawScene(cv.getContext("2d")!, side, sideTime[side], sparkWindows);
    }
  }, [sideTime, sparkWindows]);

  /* keyboard */
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (e.code === "Space") {
        e.preventDefault();
        setSidePlaying((p) => (p.L || p.R ? { L: false, R: false } : { L: true, R: true }));
      } else if (e.key === "i" || e.key === "[") {
        const t = sideTime[activeSide];
        setSelection((sel) => ({
          side: activeSide,
          start: t,
          end: Math.max(sel?.side === activeSide ? sel.end : 0, Math.min(DUR_MS, t + 800)),
        }));
      } else if (e.key === "o" || e.key === "]") {
        const t = sideTime[activeSide];
        setSelection((sel) => {
          if (!sel || sel.side !== activeSide) return { side: activeSide, start: Math.max(0, t - 800), end: t };
          return t < sel.start ? { ...sel, start: t, end: sel.start } : { ...sel, end: t };
        });
      } else if (e.key === "ArrowLeft") stepBoth(-1);
      else if (e.key === "ArrowRight") stepBoth(1);
      else if (e.key === "Escape") {
        setSelection(null);
        setClipOpen(false);
        setVlmOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [sideTime, activeSide, stepBoth]);

  /* per-side control rails */
  const railRefs = useRef<Record<Side, HTMLDivElement | null>>({ L: null, R: null });
  const timeAt = (side: Side, clientX: number) => {
    const r = railRefs.current[side]!.getBoundingClientRect();
    return Math.max(0, Math.min(DUR_MS, ((clientX - r.left) / r.width) * DUR_MS));
  };
  const onCtlDown = (side: Side) => (e: React.MouseEvent) => {
    e.preventDefault();
    const startX = e.clientX;
    const startT = timeAt(side, e.clientX);
    let moved = false;
    const move = (ev: MouseEvent) => {
      if (Math.abs(ev.clientX - startX) > 4) moved = true;
      if (!moved) return;
      const t = timeAt(side, ev.clientX); // clamped inside the rail even when the pointer goes outside
      setSelection({ side, start: Math.min(startT, t), end: Math.max(startT, t) });
    };
    const up = (ev: MouseEvent) => {
      if (!moved) setSideTime((prev) => ({ ...prev, [side]: timeAt(side, ev.clientX) }));
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  };
  const onCtlDouble = (side: Side) => (e: React.MouseEvent) => {
    setSideTime((prev) => ({ ...prev, [side]: timeAt(side, e.clientX) }));
    setSidePlaying((p) => ({ ...p, [side]: true }));
  };
  const dotDrag = (side: Side) => (e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    const move = (ev: MouseEvent) => setSideTime((prev) => ({ ...prev, [side]: timeAt(side, ev.clientX) }));
    const up = () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  };
  const togglePlaySide = (side: Side) => {
    setSidePlaying((p) => {
      if (p[side]) return { ...p, [side]: false };
      if (sideTime[side] >= DUR_MS - 1) setSideTime((prev) => ({ ...prev, [side]: 0 }));
      return { ...p, [side]: true };
    });
  };

  const selectDet = (id: string, seek = true) => {
    const d = all.find((x) => x.id === id);
    if (!d) return;
    setSelectedId(id);
    setActiveSide(d.side);
    if (seek) setSideTime((prev) => ({ ...prev, [d.side]: d.start }));
  };

  const stageBar = () => {
    if (!selection) {
      message.warning("Select a range on a timeline first.");
      return;
    }
    const d = mk({
      kind: "staged",
      classId: pickedClass,
      side: selection.side,
      start: Math.round(selection.start),
      end: Math.round(selection.end),
    });
    setStaged((s) => [...s, d]);
    setSelectedId(d.id);
    setSelection(null);
    message.info(`Staged ${cls(pickedClass).name} (${d.side}) — ${Math.round(d.end - d.start)} ms.`);
  };

  const doSave = () => {
    if (!staged.length) {
      message.warning("Nothing staged to save.");
      return;
    }
    const n = staged.length;
    const taskBase = nextTaskId.current;
    nextTaskId.current += n;
    setDetections((prev) => [
      ...prev,
      ...staged.map((d, i) => ({
        ...d,
        kind: "human" as const,
        lsTaskId: lsOnline ? taskBase + i : null,
        pendingSync: !lsOnline,
      })),
    ]);
    setStaged([]);
    setSelectedId(null);
    if (lsOnline)
      message.success(`Saved ${n} bar${n > 1 ? "s" : ""} — ${n} Label Studio task${n > 1 ? "s" : ""} created.`);
    else message.warning(`Saved ${n} locally — Label Studio offline, tasks queued.`);
  };

  const tryNext = () => {
    if (staged.length) {
      modal.confirm({
        title: "Unsaved staged detections",
        content: `${staged.length} staged bar${staged.length > 1 ? "s" : ""} will be lost.`,
        okText: "Save first",
        cancelText: "Cancel",
        onOk: doSave,
        footer: (_props, { OkBtn, CancelBtn }) => (
          <Space>
            <Button
              danger
              onClick={() => {
                setStaged([]);
                Modal.destroyAll();
                message.warning("Staged bars discarded.");
              }}
            >
              Discard &amp; continue
            </Button>
            <CancelBtn />
            <OkBtn />
          </Space>
        ),
      });
      return;
    }
    message.success("No more unverified events 🎉");
  };

  const setVerdict = (d: Det, v: "correct" | "incorrect") => {
    setDetections((prev) =>
      prev.map((x) => {
        if (x.id !== d.id) return x;
        if (v === "correct") return { ...x, verdict: "correct" };
        if (!lsOnline) return { ...x, verdict: "incorrect", pendingSync: true, lsTaskId: null };
        const tid = nextTaskId.current++;
        return { ...x, verdict: "incorrect", lsTaskId: tid, annotated: tid === 23811 };
      }),
    );
    if (v === "correct") message.success("Marked correct — verified immediately.");
    else if (lsOnline) message.info("Marked incorrect — segment sent to Label Studio.");
    else message.warning("Marked incorrect — Label Studio offline, task queued.");
  };

  const revertIncorrect = (d: Det) => {
    const doRevert = () => {
      setDetections((prev) =>
        prev.map((x) => (x.id === d.id ? { ...x, verdict: null, lsTaskId: null, pendingSync: false } : x)),
      );
      message.info(d.lsTaskId ? `Reverted — task #${d.lsTaskId} deleted.` : "Reverted.");
    };
    if (d.annotated && d.lsTaskId) {
      modal.confirm({
        title: `Label Studio task #${d.lsTaskId} already has annotations`,
        content: "Deleting destroys that annotation work.",
        okText: "Delete task",
        okButtonProps: { danger: true },
        cancelText: "Keep task",
        onOk: doRevert,
        onCancel: () => {
          setDetections((prev) => prev.map((x) => (x.id === d.id ? { ...x, verdict: null } : x)));
          message.info("Task kept — local verdict cleared only.");
        },
      });
      return;
    }
    doRevert();
  };

  const restageSaved = (d: Det) => {
    setDetections((prev) => prev.filter((x) => x.id !== d.id));
    const s: Det = { ...d, id: "d" + uid++, kind: "staged", verdict: null, lsTaskId: null, pendingSync: false };
    setStaged((prev) => [...prev, s]);
    setSelectedId(s.id);
    message.info("Re-staged — Label Studio task replaced on Save.");
  };

  const deleteSaved = (d: Det) => {
    const doDelete = () => {
      setDetections((prev) => prev.filter((x) => x.id !== d.id));
      setSelectedId(null);
      message.info("Human bar deleted.");
    };
    if (d.annotated && d.lsTaskId) {
      modal.confirm({
        title: "This bar has a Label Studio task with annotations",
        content: "Deleting destroys that annotation work.",
        okText: "Delete anyway",
        okButtonProps: { danger: true },
        onOk: doDelete,
      });
      return;
    }
    doDelete();
  };

  const runVlm = () => {
    setDetections((prev) =>
      prev.map((d) => (cls(d.classId).spark && d.kind === "ai" ? { ...d, vlm: VLM_VERDICTS[d.id] ?? "holds" } : d)),
    );
    setVlmRun(true);
  };

  const syncPending = (online: boolean) => {
    setLsOnline(online);
    if (online) {
      let resolved = 0;
      setDetections((prev) =>
        prev.map((d) => {
          if (d.pendingSync) {
            resolved += 1;
            return { ...d, pendingSync: false, lsTaskId: nextTaskId.current++ };
          }
          return d;
        }),
      );
      if (resolved) message.success(`Synced ${resolved} pending task${resolved > 1 ? "s" : ""}.`);
    }
  };

  /* staged edge drag on gantt */
  const edgeDrag = (d: Det, isLeft: boolean) => (e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    const rail = (e.currentTarget as HTMLElement).closest(".vp-lane")!.getBoundingClientRect();
    const move = (ev: MouseEvent) => {
      const t = Math.max(0, Math.min(DUR_MS, ((ev.clientX - rail.left) / rail.width) * DUR_MS));
      setStaged((prev) =>
        prev.map((x) => {
          if (x.id !== d.id) return x;
          if (isLeft) return { ...x, start: Math.min(t, x.end - FRAME_MS) };
          return { ...x, end: Math.max(t, x.start + FRAME_MS) };
        }),
      );
    };
    const up = () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  };

  /* whole-bar horizontal drag on the gantt (any kind) — click suppressed when dragged */
  const suppressClickRef = useRef<string | null>(null);
  const barDrag = (d: Det) => (e: React.MouseEvent) => {
    if (e.button !== 0) return;
    const startX = e.clientX;
    const lane = (e.currentTarget as HTMLElement).closest(".vp-lane")!.getBoundingClientRect();
    const origStart = d.start;
    const len = d.end - d.start;
    let moved = false;
    const move = (ev: MouseEvent) => {
      if (!moved && Math.abs(ev.clientX - startX) < 4) return;
      moved = true;
      const deltaMs = ((ev.clientX - startX) / lane.width) * DUR_MS;
      const ns = Math.max(0, Math.min(DUR_MS - len, origStart + deltaMs));
      if (d.kind === "staged") {
        setStaged((prev) => prev.map((x) => (x.id === d.id ? { ...x, start: ns, end: ns + len } : x)));
      } else {
        setDetections((prev) => prev.map((x) => (x.id === d.id ? { ...x, start: ns, end: ns + len } : x)));
      }
    };
    const up = () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
      if (moved) suppressClickRef.current = d.id;
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  };

  const railCls = dark ? "arc-rail arc-rail-dark" : "arc-rail";
  const pctPos = (ms: number) => `${((ms / DUR_MS) * 100).toFixed(3)}%`;
  const boxStyle: React.CSSProperties = {
    border: `1px solid ${dark ? "#303030" : "#f0f0f0"}`,
    borderRadius: 8,
    padding: "8px 10px",
  };
  const railBlock = (side: Side, last: boolean) => (
    <div
      ref={(el) => {
        railRefs.current[side] = el;
      }}
      className={railCls}
      style={{
        height: 36,
        cursor: "crosshair",
        marginBottom: last ? 0 : 4,
        overflow: "visible",
        background: side === "L" ? "rgba(255, 77, 79, 0.2)" : "rgba(82, 196, 26, 0.2)",
      }}
      onMouseDown={onCtlDown(side)}
      onDoubleClick={onCtlDouble(side)}
    >
      {[0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5, 5.5, 6].map((s) => (
        <div
          key={s}
          style={{
            position: "absolute",
            top: 0,
            bottom: 0,
            left: pctPos(s * 1000),
            width: 1,
            background: dark ? "#4a4a4a" : s % 1 === 0 ? "#b0b0b0" : "#cfcfcf",
            pointerEvents: "none",
          }}
        />
      ))}
      {LEGACY_GHOSTS.map((g, i) => (
        <Tooltip key={i} title="legacy segment">
          <div
            style={{
              position: "absolute",
              top: 6,
              height: 12,
              left: pctPos(g.start),
              width: pctPos(g.end - g.start),
              borderRadius: 4,
              background: "repeating-linear-gradient(45deg, #d9d9d9 0 4px, #efefef 4px 8px)",
            }}
          />
        </Tooltip>
      ))}
      {selection?.side === side && (
        <div
          style={{
            position: "absolute",
            top: 0,
            bottom: 0,
            left: pctPos(selection.start),
            width: pctPos(selection.end - selection.start),
            background: "rgba(22,119,255,.16)",
            borderLeft: "2px solid #1677ff",
            borderRight: "2px solid #1677ff",
            pointerEvents: "none",
          }}
        />
      )}
      <div
        style={{
          position: "absolute",
          top: 0,
          bottom: 0,
          left: pctPos(sideTime[side]),
          width: 2,
          background: side === "L" ? "#ff4d4f" : "#52c41a",
          pointerEvents: "none",
          zIndex: 6,
        }}
      />
      <div
        className="vp-grab-dot"
        onMouseDown={dotDrag(side)}
        style={{
          left: pctPos(sideTime[side]),
          top: side === "L" ? -14 : undefined,
          bottom: side === "R" ? -14 : undefined,
          background: side === "L" ? "#ff4d4f" : "#52c41a",
        }}
      />
    </div>
  );

  return (
    <PageContainer
      header={{
        title: "Verification — next (prototype)",
        breadcrumb: crumbs(["Verification next"]),
      }}
      content={
        <Space>
          <Typography.Text strong style={{ fontSize: 15 }}>
            Event 488094_right
          </Typography.Text>
          {eventVerified ? <Tag color="success">● VERIFIED</Tag> : <Tag color="error">● NOT VERIFIED</Tag>}
        </Space>
      }
      extra={[
        <Button
          key="validate-all"
          onClick={() =>
            modal.confirm({
              title: "Are you sure you want to label all detections as correct?",
              okText: "Yes, label all",
              cancelText: "Cancel",
              onOk: () => {
                setDetections((prev) => prev.map((d) => (d.kind === "ai" ? { ...d, verdict: "correct" } : d)));
                message.success("All AI detections labeled correct.");
              },
            })
          }
        >
          Validate everything
        </Button>,
        <Button key="vlm" icon={<ThunderboltFilled />} onClick={() => { if (!vlmRun) runVlm(); setVlmOpen(true); }}>
          AI Validation
        </Button>,
        <Button key="info" icon={<InfoCircleOutlined />} onClick={() => setClipOpen(true)}>
          Clip info
        </Button>,
        <Button key="next" type="primary" onClick={tryNext}>
          Next ▸
        </Button>,
      ]}
    >
      <Row gutter={[12, 12]}>
        <Col xs={24} lg={16}>
          {/* ZONE 1 videos */}
          <Card
            size="small"
            title={`Video — ${view === "both" ? "Both" : view === "L" ? "Left" : "Right"}`}
            style={{ marginBottom: 12 }}
          >
            <div
              style={{
                display: "flex",
                gap: 10,
                justifyContent: visibleSides.length === 1 ? "center" : "flex-start",
              }}
            >
              {visibleSides.map((side) => {
                const active = activeSide === side || visibleSides.length === 1;
                return (
                  <div
                    key={side}
                    className="video-frame"
                    ref={(el) => {
                      videoWrapRefs.current[side] = el;
                    }}
                    onClick={() => setActiveSide(side)}
                    style={{
                      flex: "1 1 0",
                      maxWidth: visibleSides.length === 1 ? "calc(50% - 5px)" : undefined,
                      aspectRatio: "16 / 9",
                      boxShadow: active ? "0 0 0 2px #1677ff" : "0 0 0 1px rgba(0,0,0,.12)",
                      cursor: "pointer",
                    }}
                  >
                    <canvas ref={side === "L" ? leftCv : rightCv} width={640} height={360} style={{ width: "100%", height: "100%", display: "block", objectFit: "contain" }} />
                    {eqFor(side)
                      .map((d) => {
                        const b = EQ_BOXES[d.classId];
                        return (
                          <div
                            key={d.id}
                            className={`equipment-bbox ${b.neutral ? "neutral-bbox" : ""}`}
                            style={{
                              left: `${b.nx * 100}%`,
                              top: `${b.ny * 100}%`,
                              width: `${b.nw * 100}%`,
                              height: `${b.nh * 100}%`,
                            }}
                          >
                            <div className={`equipment-bbox-label ${b.neutral ? "neutral-bbox-label" : ""}`}>{b.label}</div>
                          </div>
                        );
                      })}
                    <div
                      className="video-badge"
                      style={{
                        top: "auto",
                        bottom: 8,
                        left: side === "L" ? 8 : "auto",
                        right: side === "R" ? 8 : "auto",
                      }}
                    >
                      {side === "L" ? "LEFT" : "RIGHT"}
                    </div>
                    <div style={{ position: "absolute", top: 8, right: 8, display: "flex", gap: 4, zIndex: 5 }}>
                      <Button
                        size="small"
                        type="text"
                        icon={sidePlaying[side] ? <PauseCircleFilled /> : <PlayCircleFilled />}
                        style={{ color: "#fff", background: "rgba(0,0,0,.5)" }}
                        onClick={(e) => {
                          e.stopPropagation();
                          togglePlaySide(side);
                        }}
                      />
                      <Button
                        size="small"
                        type="text"
                        icon={<ExpandOutlined />}
                        style={{ color: "#fff", background: "rgba(0,0,0,.5)" }}
                        onClick={(e) => {
                          e.stopPropagation();
                          const el = videoWrapRefs.current[side];
                          if (!el) return;
                          if (document.fullscreenElement) void document.exitFullscreen();
                          else void el.requestFullscreen();
                        }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </Card>

          {/* ZONE 0 transport — below the video row */}
          <Card size="small" style={{ marginBottom: 12 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <Button
                type="primary"
                icon={anyPlaying ? <PauseCircleFilled /> : <PlayCircleFilled />}
                onClick={() => {
                  if (anyPlaying) {
                    setSidePlaying({ L: false, R: false });
                    return;
                  }
                  setSideTime((prev) => ({
                    L: prev.L >= DUR_MS - 1 ? 0 : prev.L,
                    R: prev.R >= DUR_MS - 1 ? 0 : prev.R,
                  }));
                  setSidePlaying({ L: true, R: true });
                }}
              >
                {anyPlaying ? "Pause both" : "Play both"}
              </Button>
              <Tooltip title="Loop">
                <Button icon={<RetweetOutlined />} type={loop ? "primary" : "default"} onClick={() => setLoop((l) => !l)} />
              </Tooltip>
              <Button icon={<StepBackwardOutlined />} onClick={() => stepBoth(-1)}>
                Previous frame
              </Button>
              <Button icon={<StepForwardOutlined />} onClick={() => stepBoth(1)}>
                Next frame
              </Button>
              <Typography.Text style={{ fontVariantNumeric: "tabular-nums" }}>
                {fmt(sideTime[activeSide])} / {fmt(DUR_MS)}
              </Typography.Text>
              <div style={{ flex: 1 }} />
              <Segmented
                value={view}
                onChange={(v) => {
                  setView(v as LaneFilter);
                  if (v !== "both") setActiveSide(v as Side);
                }}
                options={[
                  { label: "Both", value: "both" },
                  { label: "Left", value: "L" },
                  { label: "Right", value: "R" },
                ]}
              />
            </div>
          </Card>

          {/* ZONE 2 per-side control timelines — playhead crosses both */}
          <Card size="small" title="Timeline" style={{ marginBottom: 12 }}>
            <div style={{ display: "grid", gridTemplateColumns: `${LABEL_COL}px 1fr`, columnGap: COL_GAP }}>
              <div>
                {visibleSides.map((side) => (
                  <div
                    key={side}
                    style={{
                      display: "grid",
                      gridTemplateColumns: "48px 36px",
                      columnGap: 12,
                      alignItems: "center",
                      height: 36,
                      marginBottom: side === visibleSides[visibleSides.length - 1] ? 0 : 4,
                    }}
                  >
                    <span
                      style={{
                        fontSize: 12,
                        fontWeight: 700,
                        color: side === "L" ? "#ff4d4f" : "#52c41a",
                      }}
                    >
                      {side === "L" ? "LEFT" : "RIGHT"}
                    </span>
                    <Button
                      icon={sidePlaying[side] ? <PauseCircleFilled /> : <PlayCircleFilled />}
                      onClick={() => togglePlaySide(side)}
                      style={{ height: 36, width: 36, padding: 0 }}
                    />
                  </div>
                ))}
              </div>
              <div style={{ position: "relative" }}>
                {visibleSides.map((side) => railBlock(side, side === visibleSides[visibleSides.length - 1]))}
                <div style={{ position: "relative", height: 16 }}>
                  {[0, 1, 2, 3, 4, 5, 6].map((s) => (
                    <span key={s} style={{ position: "absolute", left: pctPos(s * 1000), transform: "translateX(-50%)", fontSize: 10, color: "#999" }}>
                      {s}s
                    </span>
                  ))}
                </div>
              </div>
            </div>
            <Space wrap style={{ marginTop: 8 }}>
              <Select
                value={pickedClass}
                onChange={setPickedClass}
                style={{ minWidth: 220 }}
                options={CLASSES.map((c) => ({ value: c.id, label: c.name }))}
              />
              <Button type="primary" onClick={stageBar}>
                + Add to timeline
              </Button>
            </Space>
          </Card>

          {/* ZONE 3 gantt — same scale as timeline, playhead crosses */}
          <Card size="small" title="All detections" style={{ marginBottom: 12 }}>
            <div style={{ display: "grid", gridTemplateColumns: `${LABEL_COL}px 1fr`, columnGap: COL_GAP }}>
              <div>
                {CLASSES.map((c) => (
                  <div key={c.id} style={{ height: 44, display: "flex", alignItems: "center", gap: 8, fontSize: 12, fontWeight: 600, borderBottom: `1px solid ${dark ? "#262626" : "#f0f0f0"}` }}>
                    <span style={{ width: 8, height: 8, borderRadius: 2, background: c.color, flex: "none" }} />
                    <span>{c.name}</span>
                  </div>
                ))}
              </div>
              <div style={{ position: "relative" }}>
                {[0, 1, 2, 3, 4, 5, 6].map((s) => (
                  <div key={s} style={{ position: "absolute", top: 0, bottom: 16, left: pctPos(s * 1000), width: 1, background: dark ? "#262626" : "#f0f0f0" }} />
                ))}
                {CLASSES.map((c) => (
                  <div key={c.id} style={{ position: "relative", height: 44, borderBottom: `1px solid ${dark ? "#262626" : "#f0f0f0"}` }}>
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
                        <span style={{ position: "absolute", left: 2, top: 1, fontSize: 8.5, color: "#b8b8b8" }}>{side}</span>
                        {all
                          .filter((d) => d.classId === c.id && d.side === side)
                          .map((d) => (
                            <Tooltip
                              key={d.id}
                              title={`${cls(d.classId).name} · ${d.side} · ${fmt(d.start)}–${fmt(d.end)} (${Math.round(d.end - d.start)} ms)`}
                            >
                              <div
                                onMouseDown={barDrag(d)}
                                onClick={() => {
                                  if (suppressClickRef.current === d.id) {
                                    suppressClickRef.current = null;
                                    return;
                                  }
                                  selectDet(d.id);
                                }}
                                className={`vp-bar vp-bar-${d.kind}${d.id === selectedId ? " vp-bar-selected" : ""}`}
                                style={{
                                  left: pctPos(d.start),
                                  width: pctPos(d.end - d.start),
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
                                    <span className="vp-handle vp-handle-left" onMouseDown={edgeDrag(d, true)} />
                                    <span className="vp-handle vp-handle-right" onMouseDown={edgeDrag(d, false)} />
                                  </>
                                )}
                              </div>
                            </Tooltip>
                          ))}
                      </div>
                    ))}
                  </div>
                ))}
                {/* per-side playheads crossing the gantt, same scale — L red solid, R green dashed */}
                {visibleSides.map((side) => (
                  <div
                    key={side}
                    style={{
                      position: "absolute",
                      top: 0,
                      bottom: 16,
                      left: pctPos(sideTime[side]),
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
                  {[0, 1, 2, 3, 4, 5, 6].map((s) => (
                    <span key={s} style={{ position: "absolute", left: pctPos(s * 1000), transform: "translateX(-50%)", fontSize: 10, color: "#999" }}>
                      {s}s
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </Card>

          {/* ZONE 4 gallery — LEFT | RIGHT side by side, click selects in inspector */}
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
                    {galleryItems
                      .filter(({ d }) => d.side === side)
                      .map(({ d, f, ts, src }) => (
                        <div
                          key={`${d.id}-${f}`}
                          style={{ width: 148, cursor: "pointer" }}
                          onClick={() => {
                            setSideTime((prev) => ({ ...prev, [d.side]: ts }));
                            selectDet(d.id, false);
                            setInspFrameIdx(Math.max(0, (d.frames ?? []).indexOf(f)));
                          }}
                        >
                          <img
                            src={src}
                            alt={`Frame ${f}`}
                            height={84}
                            style={{ borderRadius: 6, display: "block", width: "100%", objectFit: "cover" }}
                          />
                          <div style={{ fontSize: 10, color: "#8c8c8c", display: "flex", justifyContent: "space-between", marginTop: 2 }}>
                            <span>Frame {f}</span>
                            <span>{fmt(ts)}</span>
                          </div>
                        </div>
                      ))}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </Col>

        {/* ZONE 5 inspector */}
        <Col xs={24} lg={8}>
          <Card
            size="small"
            title={
              selected
                ? `Inspector — ${selected.kind === "ai" ? "AI Detection" : selected.kind === "human" ? "Human Label" : "Staged"}`
                : "Inspector"
            }
            style={{ marginBottom: 12 }}
            extra={
              selected ? (
                <Button size="small" type="text" icon={<CloseOutlined />} onClick={() => setSelectedId(null)} />
              ) : null
            }
          >
            {!selected ? (
              <div>
                <Typography.Text strong style={{ fontSize: 12 }}>
                  Label Studio jobs ({lsJobs.length})
                </Typography.Text>
                <div style={{ marginTop: 6 }}>
                  {lsJobs.length ? (
                    lsJobs.map((d) => (
                      <div
                        key={d.id}
                        style={{ display: "flex", alignItems: "center", gap: 8, padding: "4px 6px", borderRadius: 6, fontSize: 12, cursor: "pointer" }}
                        onClick={() => window.open(`http://127.0.0.1:8081/projects/5/data?task=${d.lsTaskId ?? ""}`, "_blank")}
                      >
                        <Tag color="blue">{d.pendingSync ? "⟳ queued" : `LS #${d.lsTaskId}`}</Tag>
                        <span>{cls(d.classId).name}</span>
                        <span style={{ color: "#8c8c8c" }}>{d.side} · {fmt(d.start)}–{fmt(d.end)}</span>
                        <Button size="small" type="text" icon={<LinkOutlined />} style={{ marginLeft: "auto" }} />
                      </div>
                    ))
                  ) : (
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      No Label Studio jobs.
                    </Typography.Text>
                  )}
                </div>
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <Tag
                    style={{
                      background: cls(selected.classId).color,
                      color: selected.classId === "yellow" ? "#000" : "#fff",
                      border: "none",
                      margin: 0,
                      fontSize: 12,
                    }}
                  >
                    {cls(selected.classId).name}
                  </Tag>
                  <Typography.Text type="secondary" style={{ marginLeft: "auto", fontSize: 12 }}>
                    {selected.side === "L" ? "Left Camera" : "Right Camera"}
                  </Typography.Text>
                </div>
                {selected.kind === "staged" ? (
                  <>
                    <Descriptions size="small" column={3} bordered>
                      <Descriptions.Item label="start">{fmt(selected.start)}</Descriptions.Item>
                      <Descriptions.Item label="end">{fmt(selected.end)}</Descriptions.Item>
                      <Descriptions.Item label="dur">{Math.round(selected.end - selected.start)} ms</Descriptions.Item>
                    </Descriptions>
                    <Space wrap>
                      <Select
                        value={selected.classId}
                        onChange={(v) =>
                          setStaged((prev) => prev.map((x) => (x.id === selected.id ? { ...x, classId: v } : x)))
                        }
                        style={{ minWidth: 180 }}
                        options={CLASSES.map((c) => ({ value: c.id, label: c.name }))}
                      />
                      <Button
                        danger
                        icon={<CloseOutlined />}
                        onClick={() => {
                          setStaged((prev) => prev.filter((x) => x.id !== selected.id));
                          setSelectedId(null);
                        }}
                      >
                        Delete staged bar
                      </Button>
                    </Space>
                  </>
                ) : selected.kind === "human" ? (
                  <>
                    <Descriptions size="small" column={3} bordered>
                      <Descriptions.Item label="start">{fmt(selected.start)}</Descriptions.Item>
                      <Descriptions.Item label="end">{fmt(selected.end)}</Descriptions.Item>
                      <Descriptions.Item label="dur">{Math.round(selected.end - selected.start)} ms</Descriptions.Item>
                    </Descriptions>
                    {selected.lsTaskId ? (
                      <Button
                        block
                        icon={<LinkOutlined />}
                        href={`http://127.0.0.1:8081/projects/5/data?task=${selected.lsTaskId}`}
                        target="_blank"
                      >
                        Label Studio task #{selected.lsTaskId}
                      </Button>
                    ) : selected.pendingSync ? (
                      <div style={{ textAlign: "center" }}>
                        <Tag>⟳ pending sync</Tag>
                      </div>
                    ) : null}
                    <Space>
                      <Button onClick={() => restageSaved(selected)}>Edit (re-stage)</Button>
                      <Button danger icon={<CloseOutlined />} onClick={() => deleteSaved(selected)}>
                        Delete
                      </Button>
                    </Space>
                  </>
                ) : (
                  <>
                    {inspImg && inspImgPreview && (
                      <Image
                        src={inspImg}
                        alt="detection frame"
                        style={{ borderRadius: 6, width: "100%" }}
                        preview={{ src: inspImgPreview, mask: "Zoom" }}
                      />
                    )}
                  </>
                )}

              </div>
            )}
          </Card>
          {selected?.kind === "ai" && (
            <>
              <Card size="small" title="AI Detection Confidence" style={{ marginBottom: 12 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <Button
                    icon={<StepBackwardOutlined />}
                    disabled={inspFrameIdx <= 0}
                    onClick={() => {
                      setInspFrameIdx((i) => Math.max(0, i - 1));
                      setSideTime((prev) => ({
                        ...prev,
                        [selected.side]: (inspFrames[Math.max(0, inspFrameIdx - 1)] ?? 0) * FRAME_MS,
                      }));
                    }}
                  >
                    Previous frame
                  </Button>
                  <Button
                    icon={<StepForwardOutlined />}
                    disabled={inspFrameIdx >= inspFrames.length - 1}
                    onClick={() => {
                      setInspFrameIdx((i) => Math.min(inspFrames.length - 1, i + 1));
                      setSideTime((prev) => ({
                        ...prev,
                        [selected.side]: (inspFrames[Math.min(inspFrames.length - 1, inspFrameIdx + 1)] ?? 0) * FRAME_MS,
                      }));
                    }}
                  >
                    Next frame
                  </Button>
                  <Typography.Text type="secondary" style={{ fontSize: 12, fontVariantNumeric: "tabular-nums", marginLeft: "auto" }}>
                    Frame {inspFrame ?? 0} · {fmt(inspFrameTs)}
                  </Typography.Text>
                </div>
              </Card>
              <Card size="small" title="AI Detection Confidence" style={{ marginBottom: 12 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap", fontSize: 12.5 }}>
                  <span>
                    {selected.tierConf ? "Spark" : "Confidence"}: <b>{((selected.baseConf ?? 0) * 100).toFixed(0)}%</b>
                  </span>
                  {selected.tierConf && (
                    <span>
                      {cls(selected.classId).name}: <b>{(selected.tierConf * 100).toFixed(0)}%</b>
                    </span>
                  )}
                  <span style={{ marginLeft: "auto" }}>
                    Timestamp: <b>{((selected.peakTs ?? 0) / 1000).toFixed(2)} s</b>
                  </span>
                </div>
              </Card>
              <Card size="small" style={{ marginBottom: 12 }}>
                {vlmRun && cls(selected.classId).spark ? (
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <Tag color={selected.vlm === "holds" ? "success" : "error"} style={{ margin: 0 }}>
                      {selected.vlm === "holds" ? "Correct" : "Incorrect"}
                    </Tag>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      AI reasoning: {VLM_EVIDENCE[selected.id] ?? "bright isolated arc"}
                    </Typography.Text>
                  </div>
                ) : (
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    AI Validation: not run
                  </Typography.Text>
                )}
              </Card>
              <Card size="small" style={{ marginBottom: 12 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <Typography.Text strong style={{ fontSize: 13 }}>
                    {selected.verdict === "correct"
                      ? `✓ Verified${selected.vlm === "notholds" ? " · ⚠ AI disagrees" : ""}`
                      : selected.verdict === "incorrect"
                        ? `✗ Sent to Label Studio${selected.pendingSync ? " — ⟳ pending sync" : ""}`
                        : "Is this detection correct?"}
                  </Typography.Text>
                  <div style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 8 }}>
                    {!selected.verdict ? (
                      <>
                        <Button type="primary" icon={<CheckOutlined />} onClick={() => setVerdict(selected, "correct")}>
                          Correct
                        </Button>
                        <Button danger icon={<CloseOutlined />} onClick={() => setVerdict(selected, "incorrect")}>
                          Incorrect
                        </Button>
                      </>
                    ) : selected.verdict === "correct" ? (
                      <Button
                        onClick={() => setDetections((prev) => prev.map((x) => (x.id === selected.id ? { ...x, verdict: null } : x)))}
                      >
                        Undo
                      </Button>
                    ) : (
                      <>
                        {selected.lsTaskId && (
                          <Button
                            type="link"
                            icon={<LinkOutlined />}
                            href={`http://127.0.0.1:8081/projects/5/data?task=${selected.lsTaskId}`}
                            target="_blank"
                          >
                            LS #{selected.lsTaskId}
                          </Button>
                        )}
                        <Button danger type="text" onClick={() => revertIncorrect(selected)}>
                          Revert
                        </Button>
                      </>
                    )}
                  </div>
                </div>
              </Card>
            </>
          )}
        </Col>
      </Row>

      {/* Clip info modal */}
      <Modal open={clipOpen} onCancel={() => setClipOpen(false)} footer={null} title="Event 488094_right">
        <Descriptions column={1} size="small" bordered>
          <Descriptions.Item label="Event ID">488094_right</Descriptions.Item>
          <Descriptions.Item label="Date">2026-06-25 · Tuen Ma Line · 2 mile sample</Descriptions.Item>
          <Descriptions.Item label="Context">Overlap section (source folder)</Descriptions.Item>
          <Descriptions.Item label="Media">left mp4 6.0 s 25 fps · right mp4 6.0 s 25 fps · jpg snapshots</Descriptions.Item>
          <Descriptions.Item label="Models">spark-dualhead-v2.1 · yolo-ohl-v1 · minicpm-v-4.6 (validator)</Descriptions.Item>
          <Descriptions.Item label="human_label (derived)">
            <b>{derivedHumanLabel}</b>
          </Descriptions.Item>
          <Descriptions.Item label="Verdicts">
            {aiDets.filter((d) => d.verdict).length}/{aiDets.length} verified · {staged.length} staged
          </Descriptions.Item>
        </Descriptions>
      </Modal>

      {/* VLM modal */}
      <Modal
        open={vlmOpen}
        onCancel={() => setVlmOpen(false)}
        title="AI Validation"
        footer={[
          <Button key="rerun" onClick={runVlm}>
            Re-run
          </Button>,
          <Button key="close" type="primary" onClick={() => setVlmOpen(false)}>
            Close
          </Button>,
        ]}
      >
        {detections
          .filter((d) => d.kind === "ai" && cls(d.classId).spark)
          .map((d) => (
            <Alert
              key={d.id}
              type={d.vlm === "notholds" ? "error" : "success"}
              showIcon
              style={{ marginBottom: 8 }}
              message={
                <span>
                  <b>{cls(d.classId).name}</b> {d.side} {fmt(d.start)}–{fmt(d.end)} — {d.vlm === "notholds" ? "does not hold" : "holds"}: {VLM_EVIDENCE[d.id] ?? "bright isolated arc"}
                </span>
              }
            />
          ))}
      </Modal>
    </PageContainer>
  );
}
