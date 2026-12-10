import type { Dispatch, MutableRefObject, SetStateAction } from "react";
import type { Det } from "./mapEventToDetections";
import { MIN_SEGMENT_FRAME_MS } from "./videoFrame";

const FRAME_MS = MIN_SEGMENT_FRAME_MS;

type SetStaged = Dispatch<SetStateAction<Det[]>>;
type SetDetections = Dispatch<SetStateAction<Det[]>>;

export function attachBarDrag(
  d: Det,
  ganttDurMs: number,
  setStaged: SetStaged,
  setDetections: SetDetections,
  suppressClickRef: MutableRefObject<string | null>,
) {
  return (e: React.MouseEvent) => {
    if (e.button !== 0) return;
    const startX = e.clientX;
    const lane = (e.currentTarget as HTMLElement).closest(".vp-lane")!.getBoundingClientRect();
    const origStart = d.start;
    const len = d.end - d.start;
    let moved = false;
    const move = (ev: MouseEvent) => {
      if (!moved && Math.abs(ev.clientX - startX) < 4) return;
      moved = true;
      const deltaMs = ((ev.clientX - startX) / lane.width) * ganttDurMs;
      const ns = Math.max(0, Math.min(ganttDurMs - len, origStart + deltaMs));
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
}

export function attachEdgeDrag(d: Det, ganttDurMs: number, setStaged: SetStaged) {
  return (isLeft: boolean) => (e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    const rail = (e.currentTarget as HTMLElement).closest(".vp-lane")!.getBoundingClientRect();
    const move = (ev: MouseEvent) => {
      const t = Math.max(0, Math.min(ganttDurMs, ((ev.clientX - rail.left) / rail.width) * ganttDurMs));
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
}