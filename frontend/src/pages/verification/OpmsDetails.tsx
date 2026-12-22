import dayjs from "dayjs";
import type { AlarmSummary } from "../../api";

/** MTR line names and colours, for the alarm's line. */
export const LINES: Record<string, { name: string; color: string }> = {
  ael: { name: "Airport Express", color: "#00888A" },
  drl: { name: "Disneyland Resort Line", color: "#F173AC" },
  eal: { name: "East Rail Line", color: "#5EB6E4" },
  isl: { name: "Island Line", color: "#0075C2" },
  ktl: { name: "Kwun Tong Line", color: "#00AB4E" },
  sil: { name: "South Island Line", color: "#B5BD00" },
  tcl: { name: "Tung Chung Line", color: "#F7943E" },
  tkl: { name: "Tseung Kwan O Line", color: "#7D499D" },
  tml: { name: "Tuen Ma Line", color: "#9A3B26" },
  twl: { name: "Tsuen Wan Line", color: "#E2231A" },
};
const TRACKS: Record<string, string> = { UP: "Up track", DN: "Down track" };

/** What OPMS recorded about the alarm. */
export function OpmsDetails({ alarm }: { alarm: AlarmSummary }) {
  const line = LINES[alarm.line_code];
  return (
    <>
      <div className="vf-kv-title">OPMS alarm</div>
      <dl className="vf-kv">
        <dt>Fault</dt>
        <dd>
          {alarm.fault_type ?? "—"}
          {alarm.fault_value !== null ? ` · ${alarm.fault_value}${alarm.fault_unit ? ` ${alarm.fault_unit}` : ""}` : ""}
          {alarm.grade ? ` · grade ${alarm.grade}` : ""}
        </dd>
        <dt>Train</dt>
        <dd>
          {line?.name ?? alarm.line_code} · {alarm.train_no}
        </dd>
        <dt>Station</dt>
        <dd>{alarm.station ?? "—"}</dd>
        <dt>Next Station</dt>
        <dd>{alarm.next_station ?? "—"}</dd>
        {/* The OPMS spec gives no units; the overlay on its clips prints m and km/h. */}
        <dt>Distance from last station</dt>
        <dd>{alarm.distance_from_last_station !== null ? `${alarm.distance_from_last_station} m` : "—"}</dd>
        <dt>Direction</dt>
        <dd>{alarm.track ? (TRACKS[alarm.track] ?? alarm.track) : "—"}</dd>
        <dt>Chainage</dt>
        <dd>{alarm.chainage !== null ? `${Math.round(Number(alarm.chainage))} m (from station midpoint)` : "—"}</dd>
        <dt>Nearest equipment</dt>
        <dd>
          {alarm.equipment_name && alarm.equipment_distance != null
            ? `${alarm.equipment_name} (${alarm.equipment_kind}), ${
                alarm.equipment_distance > 0 ? `${Math.round(alarm.equipment_distance)} m away` : "at this chainage"
              }`
            : "—"}
        </dd>
        <dt>Speed</dt>
        <dd>{alarm.speed !== null ? `${alarm.speed} km/h` : "—"}</dd>
        <dt>Section</dt>
        <dd>{alarm.fault_section ?? "—"}</dd>
        <dt>Occurred</dt>
        <dd>{dayjs(alarm.occurred_at).format("D MMM YYYY, HH:mm:ss")}</dd>
      </dl>
    </>
  );
}
