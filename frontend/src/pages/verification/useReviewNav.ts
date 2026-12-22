import { useState } from "react";
import { App } from "antd";
import { useLocation, useNavigate } from "react-router-dom";
import type { AlarmSummary } from "../../api";
import { alarmPath, extendReviewList, loadReviewList, type ReviewItem, type ReviewList } from "./reviewList";

/**
 * Previous and Next through the alarms opened from the Alarm Queue (see reviewList.ts), and this
 * alarm's OPMS details: from the queue's row it was opened with, else from that list.
 * `guard` asks before discarding unsaved labels; `fallbackNext` is used when the alarm was not
 * opened from the queue (a pasted link), and goes to the next unverified event.
 */
export function useReviewNav(eventId: string | undefined, guard: (go: () => void) => void, fallbackNext: () => void) {
  const navigate = useNavigate();
  const location = useLocation();
  const { message } = App.useApp();
  const [list, setList] = useState<ReviewList | null>(loadReviewList);
  const [loadingMore, setLoadingMore] = useState(false);

  const items = list?.items ?? [];
  const idx = eventId ? items.findIndex((i) => i.alarm.source_alarm_id === eventId) : -1;
  const stateAlarm = (location.state as { alarm?: AlarmSummary } | null)?.alarm;
  const alarm =
    (stateAlarm && stateAlarm.source_alarm_id === eventId ? stateAlarm : null) ?? (idx >= 0 ? items[idx].alarm : null);
  const prev = idx > 0 ? items[idx - 1] : null;
  const next = idx >= 0 ? (items[idx + 1] ?? null) : null;

  const open = (item: ReviewItem) => guard(() => navigate(alarmPath(item), { state: { alarm: item.alarm } }));
  const lastOne = () => message.info("This is the last alarm in the queue.");

  const goNext = async () => {
    if (idx < 0) return fallbackNext();
    if (next) return open(next);
    setLoadingMore(true);
    try {
      const longer = await extendReviewList(list!);
      const found = longer.items[idx + 1];
      setList(longer);
      if (found) open(found);
      else lastOne();
    } catch {
      message.error("Could not load more alarms from the queue");
    } finally {
      setLoadingMore(false);
    }
  };

  return {
    alarm,
    inList: idx >= 0,
    position: (list?.offset ?? 0) + idx + 1,
    total: list?.total ?? 0,
    prev: prev?.alarm ?? null,
    hasNext: Boolean(next || list?.cursor),
    goPrev: () => prev && open(prev),
    goNext,
    loadingMore,
  };
}
