/** Timeline clock display (mm:ss.cs). */
export function fmtTimelineMs(ms: number): string {
  const s = Math.floor(ms / 1000);
  const cs = Math.floor((ms % 1000) / 10);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}.${String(cs).padStart(2, "0")}`;
}

export function ganttTickTimes(durationMs: number): number[] {
  const step =
    durationMs <= 8000 ? 1000 : Math.ceil(durationMs / 6 / 1000) * 1000;
  const count = Math.floor(durationMs / step) + 1;
  return Array.from({ length: count }, (_, i) => i * step);
}

export function pctOfDuration(ms: number, durationMs: number): string {
  return `${((ms / durationMs) * 100).toFixed(3)}%`;
}