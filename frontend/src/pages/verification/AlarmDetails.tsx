import { CheckOutlined } from "@ant-design/icons";
import dayjs from "dayjs";
import type { ReactNode } from "react";
import type { AlarmSummary, EventView } from "../../api";
import { contextSectionTitle } from "../../constants";

/** MTR line names, by the code OACS uses. */
const LINE_NAMES: Record<string, string> = {
  ael: "Airport Express",
  drl: "Disneyland Resort Line",
  eal: "East Rail Line",
  isl: "Island Line",
  ktl: "Kwun Tong Line",
  sil: "South Island Line",
  tcl: "Tung Chung Line",
  tkl: "Tseung Kwan O Line",
  tml: "Tuen Ma Line",
  twl: "Tsuen Wan Line",
};
const TRACKS: Record<string, string> = { UP: "Up", DN: "Down" };

/** The API sends decimals as text; null when there is no number. */
const num = (value: number | string | null | undefined) =>
  value === null || value === undefined || value === "" ? null : Number(value);
const metres = (value: number) => `${Math.round(value).toLocaleString()} m`;

/** What is known about the alarm on the page: what OPMS recorded, its footage and its review. */
export function AlarmDetails({
  alarm,
  event,
  sparkModel,
  viewOnly,
}: {
  /** Null for a demo event that has no OPMS record at hand. */
  alarm: AlarmSummary | null | undefined;
  event: EventView;
  sparkModel: string | null | undefined;
  /** An alarm that AI and labels do not work on yet, so it has no review to show. */
  viewOnly: boolean;
}) {
  const context = event.context_label && event.context_label !== "—" ? contextSectionTitle(event.context_label) : null;
  return (
    <div className="vf-details">
      {alarm && <OpmsRecord alarm={alarm} context={context} />}
      {/* Without any file, the page says so in place of the player. */}
      {(!viewOnly || event.left_mp4 || event.left_jpg || event.right_mp4 || event.right_jpg) && (
        <Group title="Footage">
          <Footage event={event} />
        </Group>
      )}
      {alarm ? (
        <Group title="Record">
          <Row label="Line">{LINE_NAMES[alarm.line_code] ?? alarm.line_code.toUpperCase()}</Row>
          <Row label="Train">{alarm.train_no}</Row>
          <Row label="Time">{dayjs(alarm.occurred_at).format("D MMM YYYY, HH:mm:ss")}</Row>
        </Group>
      ) : (
        <Group title="Record">
          <Row label="Date">{event.event_date && dayjs(event.event_date).format("D MMM YYYY")}</Row>
          <Row label="Context">{context}</Row>
        </Group>
      )}
      {viewOnly && <p className="vf-details-note">Reviewing OPMS alarms is not available yet.</p>}
      {!viewOnly && (
        <Group title="Review">
          <Row label="Spark model" empty="Not run">
            {sparkModel}
          </Row>
          <Row label="Detections" empty="Not reviewed yet">
            {event.detection_verdict === "correct"
              ? "Correct"
              : event.detection_verdict === "incorrect"
                ? "Incorrect"
                : null}
          </Row>
        </Group>
      )}
    </div>
  );
}

function OpmsRecord({ alarm, context }: { alarm: AlarmSummary; context: string | null }) {
  const value = num(alarm.fault_value);
  const past = num(alarm.distance_from_last_station);
  const chainage = num(alarm.chainage);
  const speed = num(alarm.speed);
  const away = num(alarm.equipment_distance);
  const track = alarm.track && alarm.track !== "?" ? (TRACKS[alarm.track] ?? alarm.track) : null;
  const hasRoute = Boolean(alarm.station && alarm.next_station);
  // OPMS names the section after its two stations, which the route already shows.
  const sectionIsRoute = hasRoute && alarm.fault_section === `${alarm.station} - ${alarm.next_station}`;
  return (
    <>
      <div className="vf-figures">
        {value !== null ? (
          <Figure label={alarm.fault_type ?? "Fault"} value={value.toLocaleString()} unit={alarm.fault_unit} />
        ) : (
          <Figure label="Fault" value={alarm.fault_type} />
        )}
        {/* The OPMS spec gives no units; the overlay on its clips prints m and km/h. */}
        <Figure label="Train speed" value={speed?.toLocaleString()} unit="km/h" />
        <Figure label="Grade" value={alarm.grade} />
      </div>

      <Group title="Location">
        {hasRoute && (
          <ol className="vf-route">
            <li className="vf-stop">
              <span className="vf-stop-name">{alarm.station}</span>
              <span className="vf-stop-note">Last station</span>
            </li>
            <li className="vf-stop vf-stop-alarm">
              <span className="vf-stop-name">Alarm</span>
              <span className="vf-stop-note">
                {past !== null ? `${metres(past)} from ${alarm.station}` : "Distance not recorded"}
              </span>
            </li>
            <li className="vf-stop">
              <span className="vf-stop-name">{alarm.next_station}</span>
              <span className="vf-stop-note">Next station</span>
            </li>
          </ol>
        )}
        {!hasRoute && (alarm.station || alarm.next_station) && (
          <>
            <Row label="Last station">{alarm.station}</Row>
            <Row label="Next station">{alarm.next_station}</Row>
            <Row label="From last station">{past !== null && metres(past)}</Row>
          </>
        )}
        {!sectionIsRoute && <Row label="Section">{alarm.fault_section}</Row>}
        <Row label="Track">{track}</Row>
        <Row label="Chainage" note="From the station midpoint">
          {chainage !== null && metres(chainage)}
        </Row>
        <Row
          label="Nearest equipment"
          note={[alarm.equipment_kind, away !== null && (away > 0 ? `${metres(away)} away` : "at this chainage")]
            .filter(Boolean)
            .join(", ")}
        >
          {away !== null && alarm.equipment_name}
        </Row>
        {context && <Row label="Context">{context}</Row>}
      </Group>
    </>
  );
}

/** One of the key numbers at the top. */
function Figure({ label, value, unit }: { label: string; value?: string | null; unit?: string | null }) {
  return (
    <div className="vf-figure">
      <div className="vf-figure-label">{label}</div>
      {value ? (
        <div className="vf-figure-value">
          {value}
          {unit && <span> {unit}</span>}
        </div>
      ) : (
        <div className="vf-figure-value vf-row-empty" aria-label="Not recorded">
          –
        </div>
      )}
    </div>
  );
}

/** Which of the four files are here. */
function Footage({ event }: { event: EventView }) {
  const cell = (here: boolean) =>
    here ? (
      <td>
        <CheckOutlined className="vf-file-here" aria-label="Here" />
      </td>
    ) : (
      <td className="vf-file-missing">Missing</td>
    );
  return (
    <table className="vf-files">
      <thead>
        <tr>
          <th scope="col">Camera</th>
          <th scope="col">Video</th>
          <th scope="col">Image</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <th scope="row">Left</th>
          {cell(Boolean(event.left_mp4))}
          {cell(Boolean(event.left_jpg))}
        </tr>
        <tr>
          <th scope="row">Right</th>
          {cell(Boolean(event.right_mp4))}
          {cell(Boolean(event.right_jpg))}
        </tr>
      </tbody>
    </table>
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="vf-group">
      <h3 className="vf-group-title">{title}</h3>
      {children}
    </section>
  );
}

/** One fact; without a value it says so, and the note about the value is left out. */
function Row({
  label,
  note,
  empty = "Not recorded",
  children,
}: {
  label: string;
  note?: string;
  empty?: string;
  children: ReactNode;
}) {
  return (
    <div className="vf-row">
      <span className="vf-row-label">{label}</span>
      {children ? (
        <span className="vf-row-value">
          {children}
          {note && <span className="vf-row-note">{note}</span>}
        </span>
      ) : (
        <span className="vf-row-value vf-row-empty">{empty}</span>
      )}
    </div>
  );
}
