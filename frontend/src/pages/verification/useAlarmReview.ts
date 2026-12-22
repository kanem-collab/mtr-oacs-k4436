import { useCallback, useEffect, useRef, useState } from "react";
import { App } from "antd";
import {
  ApiError,
  fetchAlarmClasses,
  fetchAlarmReview,
  saveAlarmReview,
  type AlarmClass,
  type AlarmDetail,
  type AlarmReview,
  type AlarmVerdict,
  type ArcTime,
} from "../../api";

export interface ReviewDraft {
  verdict: AlarmVerdict | null;
  classes: string[];
  segments: ArcTime[];
  note: string;
}

/** The form starts from the current label. Its note stays in the history: a new label has its own. */
function draftFrom(review: AlarmReview | null): ReviewDraft {
  const label = review?.labels[0];
  return {
    // Uncertain is no longer offered: an alarm left uncertain needs a verdict.
    verdict: label && label.verdict !== "uncertain" ? label.verdict : null,
    classes: [...new Set(label?.classes.flatMap((c) => c.current_codes))],
    segments: label?.segments ?? [],
    note: "",
  };
}

const contents = (d: ReviewDraft) =>
  JSON.stringify([
    d.verdict,
    [...d.classes].sort(),
    d.segments.map((s) => `${s.camera} ${s.start_ms} ${s.end_ms}`).sort(),
    d.note.trim(),
  ]);

/** What is missing before the draft can be saved, or null. Only the verdict is required. */
function missingFrom(draft: ReviewDraft): string | null {
  return draft.verdict ? null : "Choose whether the alarm is real.";
}

/** A person's review of an alarm from the database: its history, and the form for a new label. */
export function useAlarmReview(alarm: AlarmDetail | null) {
  const { message } = App.useApp();
  const id = alarm?.id ?? null;
  const [loaded, setLoaded] = useState<AlarmReview | null>(null);
  const [classes, setClasses] = useState<AlarmClass[]>([]);
  const [draft, setDraft] = useState<ReviewDraft>(draftFrom(null));
  const [failed, setFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  const idRef = useRef(id);
  idRef.current = id;

  const load = useCallback(async () => {
    if (!id) return;
    setFailed(false);
    try {
      const [list, review] = await Promise.all([fetchAlarmClasses(), fetchAlarmReview(id)]);
      if (idRef.current !== id) return;
      setClasses(list);
      setLoaded(review);
      setDraft(draftFrom(review));
    } catch {
      if (idRef.current === id) setFailed(true);
    }
  }, [id]);

  useEffect(() => void load(), [load]);

  // Until this alarm's own review is here, what is loaded belongs to the one before.
  const review = loaded && loaded.alarm_id === id ? loaded : null;
  const dirty = review !== null && contents(draft) !== contents(draftFrom(review));
  // Read by the guard on leaving, which may run before the page renders again after a save.
  const dirtyRef = useRef(false);
  dirtyRef.current = dirty;

  /** Saves the draft as a new label. Returns whether it worked. */
  const save = async (): Promise<boolean> => {
    if (!id || !review || !draft.verdict) return false;
    setSaving(true);
    try {
      const saved = await saveAlarmReview(id, {
        previous_label_id: review.labels[0]?.id ?? null,
        verdict: draft.verdict,
        classes: draft.classes,
        segments: draft.segments,
        note: draft.note.trim() || null,
      });
      dirtyRef.current = false;
      if (idRef.current === id) {
        setLoaded(saved);
        setDraft(draftFrom(saved));
      }
      message.success("Review saved");
      return true;
    } catch (err) {
      if (err instanceof ApiError && err.code === "label_changed") {
        // Show the other person's label, and keep what was entered here.
        const latest = await fetchAlarmReview(id).catch(() => null);
        if (latest && idRef.current === id) setLoaded(latest);
        message.warning("Someone else has just reviewed this alarm. Check their review below, then save again if yours still stands.", 8);
      } else {
        message.error(err instanceof Error ? `Could not save the review: ${err.message}` : "Could not save the review");
      }
      return false;
    } finally {
      setSaving(false);
    }
  };

  return {
    review,
    classes,
    draft,
    change: (part: Partial<ReviewDraft>) => setDraft((d) => ({ ...d, ...part })),
    missing: missingFrom(draft),
    dirty,
    dirtyRef,
    failed,
    reload: load,
    saving,
    save,
  };
}
