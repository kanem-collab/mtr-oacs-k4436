import { ApiError, fetchAlarms, fetchEvent, type AlarmQuery, type AlarmSummary } from "../../api";

/**
 * The alarms the reviewer is stepping through: the Alarm Queue's rows, in the queue's order and
 * with its filters, saved when an alarm is opened from the queue. Previous and Next on the
 * verification page walk this list; past its end, the queue's next page is fetched with the saved query and cursor. Kept in sessionStorage,
 * so it lasts as long as the browser tab.
 */
export interface ReviewItem {
  alarm: AlarmSummary;
  /** Whether the demo store has an event for it, so it opens in the review tools. */
  reviewable: boolean;
}

export interface ReviewList {
  query: AlarmQuery;
  /** Alarms before the first item: the queue page it was opened from starts there. */
  offset: number;
  /** Every alarm matching the query, on all pages. */
  total: number;
  /** Opens the queue's page after the last one loaded; null when there is none. */
  cursor: string | null;
  items: ReviewItem[];
}

/** The page that shows the alarm: the review tools for a demo event, else the alarm's own page. */
export const alarmPath = ({ alarm, reviewable }: ReviewItem) =>
  reviewable ? `/verify/${alarm.source_alarm_id}` : `/alarms/${alarm.id}`;

const KEY = "oacs.reviewList";

export function saveReviewList(list: ReviewList) {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(list));
  } catch {
    /* storage unavailable: Previous and Next fall back to the queue */
  }
}

export function loadReviewList(): ReviewList | null {
  try {
    const raw = sessionStorage.getItem(KEY);
    const list = raw ? (JSON.parse(raw) as ReviewList) : null;
    // A list saved by an older version of the page has no total: ignore it.
    return list && typeof list.total === "number" && Array.isArray(list.items) ? list : null;
  } catch {
    return null;
  }
}

/** Whether the demo store has an event (footage, AI results) for the alarm. */
async function hasEvent(alarm: AlarmSummary): Promise<boolean> {
  try {
    await fetchEvent(alarm.source_alarm_id);
    return true;
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return false;
    throw err;
  }
}

/** Adds the queue's next page to the list, saves it and returns it. */
export async function extendReviewList(list: ReviewList): Promise<ReviewList> {
  if (!list.cursor) return list;
  const page = await fetchAlarms({ ...list.query, cursor: list.cursor });
  const ok = await Promise.all(page.items.map(hasEvent));
  const known = new Set(list.items.map((i) => i.alarm.id));
  const longer: ReviewList = {
    ...list,
    total: page.total,
    cursor: page.next_cursor,
    items: [
      ...list.items,
      ...page.items.filter((a) => !known.has(a.id)).map((alarm, i) => ({ alarm, reviewable: ok[i] })),
    ],
  };
  saveReviewList(longer);
  return longer;
}
