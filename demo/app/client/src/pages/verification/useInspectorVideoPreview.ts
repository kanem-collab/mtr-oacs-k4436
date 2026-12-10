import { useEffect, useState } from "react";
import type { UiSide as Side } from "./mapEventToDetections";

/** Paused snapshot from the same <video> as the main panel (boxes are baked into the MP4). */
export function useInspectorVideoPreview(
  side: Side | null,
  timelineMs: number,
  videoEl: HTMLVideoElement | null,
  enabled: boolean,
): string | null {
  const [url, setUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!enabled || !side || !videoEl) {
      setUrl(null);
      return;
    }

    let cancelled = false;

    const capture = () => {
      if (cancelled || videoEl.readyState < 2 || !videoEl.videoWidth) return;
      const canvas = document.createElement("canvas");
      canvas.width = videoEl.videoWidth;
      canvas.height = videoEl.videoHeight;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.drawImage(videoEl, 0, 0, canvas.width, canvas.height);
      setUrl(canvas.toDataURL("image/jpeg", 0.9));
    };

    const onSeeked = () => {
      requestAnimationFrame(() => requestAnimationFrame(capture));
    };

    videoEl.addEventListener("seeked", onSeeked);
  // After parent seekSideTo resolves, seeked should have fired; if not (tiny delta), capture once.
    const fallback = window.setTimeout(() => {
      if (!cancelled && !videoEl.seeking) onSeeked();
    }, 120);

    return () => {
      cancelled = true;
      window.clearTimeout(fallback);
      videoEl.removeEventListener("seeked", onSeeked);
    };
  }, [enabled, side, timelineMs, videoEl]);

  return url;
}