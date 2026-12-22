import { theme } from "antd";
import dayjs from "dayjs";
import type { AlarmSummary, EventView } from "../../api";
import { ALARM_STATUS, contextSectionTitle } from "../../constants";
import { Pill } from "./VerificationSection";

/** The page's title: the alarm and its status, then where and when it happened. The rest is in the details. */
export function AlarmHeading({
  event,
  alarm,
  verified,
  status,
  neutral,
  ai,
}: {
  event: EventView;
  /** Null for a demo event that has no OPMS record at hand. */
  alarm: AlarmSummary | null | undefined;
  verified: boolean;
  /** The status of an alarm from the database; null for a demo event, which has `verified`. */
  status: string | null;
  /** A hex grey: a pill tints its colour. */
  neutral: string;
  /** The AI's result; null for an alarm the AI does not work on yet. */
  ai: { label: string; color: string } | null;
}) {
  const { token } = theme.useToken();
  const place = alarm ? alarm.fault_section?.replace(/\s+-\s+/, " → ") : contextSectionTitle(event.context_label);
  const facts = alarm
    ? [
        dayjs(alarm.occurred_at).format("D MMM YYYY, HH:mm"),
      ]
    : event.event_date
      ? [dayjs(event.event_date).format("D MMM YYYY")]
      : [];
  return (
    <div style={{ minWidth: 0 }}>
      <div className="vf-title-row">
        <h1 className="vf-title">Alarm {event.event_id}</h1>
        {status ? (
          <Pill color={ALARM_STATUS[status]?.color ?? neutral} dot>
            {ALARM_STATUS[status]?.text ?? status}
          </Pill>
        ) : (
          <Pill color={verified ? token.colorSuccess : neutral} dot>
            {verified ? "Verified" : "Not Verified"}
          </Pill>
        )}
        {ai && <Pill color={ai.color}>AI: {ai.label}</Pill>}
      </div>
      <ul className="vf-meta">
        {place && place !== "—" && <li className="vf-meta-place">{place}</li>}
        {facts.map((fact) => (
          <li key={fact}>{fact}</li>
        ))}
      </ul>
    </div>
  );
}
