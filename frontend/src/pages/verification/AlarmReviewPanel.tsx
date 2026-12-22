import { CheckOutlined, CloseOutlined, PlusOutlined } from "@ant-design/icons";
import { Button, Input, Radio, Spin } from "antd";
import dayjs from "dayjs";
import type { AlarmClass, AlarmLabel, AlarmVerdict, ArcTime } from "../../api";
import { ReadOnly } from "../../components/ReadOnly";
import { fmtTimelineMs } from "./fmt";
import { CLASS_DESCRIPTIONS, REVIEW_FIELDS, type ReviewField } from "./reviewFields";
import { SIDE_COLOR } from "./VerificationSection";
import type { useAlarmReview } from "./useAlarmReview";

/** Every verdict a label can have, for the history. */
const VERDICTS: Record<AlarmVerdict, string> = {
  true_alarm: "True alarm",
  false_alarm: "False alarm",
  uncertain: "Uncertain",
};
/** The verdicts a reviewer chooses from: an alarm is true or false. */
const CHOICES: AlarmVerdict[] = ["true_alarm", "false_alarm"];
const CAMERAS = { left: "Left", right: "Right" } as const;
const NOTE_MAX = 2000;

const seconds = (s: ArcTime) => `${((s.end_ms - s.start_ms) / 1000).toFixed(2)} s`;

/** The Review tab of an alarm from the database: is it real, what is it, and when did it happen. */
export function AlarmReviewPanel({
  form,
  canReview,
  selection,
  addSelection,
  timeOf,
  seek,
  saveAndNext,
}: {
  form: ReturnType<typeof useAlarmReview>;
  canReview: boolean;
  /** The range marked on the timeline, in the clip's own time. */
  selection: ArcTime | null;
  addSelection: () => void;
  /** Where a time of the clip is on the timeline. */
  timeOf: (segment: ArcTime, ms: number) => number;
  seek: (segment: ArcTime) => void;
  /** Null on the last alarm of the queue, or when the alarm was not opened from it. */
  saveAndNext: (() => void) | null;
}) {
  const { review, classes, draft, change, missing, dirty, saving } = form;
  if (form.failed) {
    return (
      <div className="vf-pick-hint">
        The review did not load.{" "}
        <Button type="link" size="small" onClick={() => void form.reload()}>
          Try again
        </Button>
      </div>
    );
  }
  if (!review) return <Spin style={{ display: "block", margin: "32px auto" }} />;

  const range = (s: ArcTime) => `${fmtTimelineMs(timeOf(s, s.start_ms))}–${fmtTimelineMs(timeOf(s, s.end_ms))}`;
  const toggle = (code: string) =>
    change({ classes: draft.classes.includes(code) ? draft.classes.filter((c) => c !== code) : [...draft.classes, code] });
  const named = new Set(REVIEW_FIELDS.flatMap((f) => f.codes));
  const others = classes.filter((c) => !named.has(c.code));
  const fields: ReviewField[] = others.length
    ? [...REVIEW_FIELDS, { title: "Other classes", codes: others.map((c) => c.code) }]
    : REVIEW_FIELDS;

  const arcs = (
    <>
      {draft.segments.map((s, i) => (
        <div key={`${s.camera}-${s.start_ms}-${s.end_ms}`} className="vf-arc">
          <button type="button" className="vf-arc-go" title="Go to this arc" onClick={() => seek(s)}>
            <span className="vf-side-dot" style={{ background: SIDE_COLOR[s.camera === "left" ? "L" : "R"] }} />
            {CAMERAS[s.camera]} {range(s)}
            <span className="vf-arc-len">{seconds(s)}</span>
          </button>
          <Button
            size="small"
            type="text"
            icon={<CloseOutlined />}
            aria-label={`Remove ${CAMERAS[s.camera].toLowerCase()} ${range(s)}`}
            onClick={() => change({ segments: draft.segments.filter((_, at) => at !== i) })}
          />
        </div>
      ))}
      {selection && (
        <Button block icon={<PlusOutlined />} onClick={addSelection}>
          Add {CAMERAS[selection.camera].toLowerCase()} {range(selection)} ({seconds(selection)})
        </Button>
      )}
    </>
  );

  return (
    <div className="vf-form">
      <ReadOnly allowed={canReview && !saving}>
        <section className="vf-step">
          <h3 className="vf-step-title" id="vf-verdict">
            Is this alarm real?
          </h3>
          <Radio.Group
            block
            optionType="button"
            buttonStyle="solid"
            aria-labelledby="vf-verdict"
            value={draft.verdict}
            onChange={(e) => change({ verdict: e.target.value as AlarmVerdict })}
            options={CHOICES.map((value) => ({ value, label: VERDICTS[value] }))}
          />
        </section>

        <section className="vf-step">
          <h3 className="vf-step-title">
            What did you see? <span>Choose any that apply</span>
          </h3>
          {fields.map((field) => (
            <div key={field.title} className="vf-choice-group" role="group" aria-label={field.title}>
              <div className="vf-choice-title">{field.title}</div>
              {field.hint && <div className="vf-section-hint">{field.hint}</div>}
              {field.codes
                .map((code) => classes.find((c) => c.code === code))
                .filter((c): c is AlarmClass => Boolean(c))
                .map((c) => (
                  <Choice key={c.code} cls={c} on={draft.classes.includes(c.code)} toggle={() => toggle(c.code)} />
                ))}
              {field.arcs && arcs}
            </div>
          ))}
        </section>

        <section className="vf-step">
          <label className="vf-step-title" htmlFor="vf-note">
            Note <span>Optional</span>
          </label>
          <Input.TextArea
            id="vf-note"
            autoSize={{ minRows: 2, maxRows: 8 }}
            maxLength={NOTE_MAX}
            value={draft.note}
            onChange={(e) => change({ note: e.target.value })}
          />
        </section>
      </ReadOnly>

      {canReview ? (
        <div className="vf-save-bar">
          {missing && <div className="vf-section-hint">{missing}</div>}
          {!missing && !dirty && review.labels.length > 0 && <div className="vf-section-hint">No changes to save.</div>}
          <div className="vf-save">
            <Button
              type={saveAndNext ? "default" : "primary"}
              disabled={!dirty || missing !== null}
              loading={saving}
              onClick={() => void form.save()}
            >
              Save
            </Button>
            {saveAndNext && (
              <Button type="primary" disabled={!dirty || missing !== null || saving} onClick={saveAndNext}>
                Save &amp; next
              </Button>
            )}
          </div>
        </div>
      ) : (
        <div className="vf-section-hint vf-save-hint">You can view reviews but not make them.</div>
      )}

      {review.labels.length > 0 && (
        <>
          <div className="vf-divider" />
          <h3 className="vf-group-title">History</h3>
          <ol className="vf-history">
            {review.labels.map((label) => (
              <HistoryEntry key={label.id} label={label} range={range} />
            ))}
          </ol>
        </>
      )}
    </div>
  );
}

/** One class to tick: its name, and how the table says to tell it apart. */
function Choice({ cls, on, toggle }: { cls: AlarmClass; on: boolean; toggle: () => void }) {
  const description = CLASS_DESCRIPTIONS[cls.code];
  return (
    <button type="button" className="vf-choice" aria-pressed={on} onClick={toggle}>
      <span className="vf-choice-box">{on && <CheckOutlined />}</span>
      <span className="vf-choice-text">
        <span className="vf-choice-name">
          <span className="vf-swatch" style={{ background: cls.colour }} />
          {cls.name}
        </span>
        {description && <span className="vf-choice-desc">{description}</span>}
      </span>
    </button>
  );
}

function HistoryEntry({ label, range }: { label: AlarmLabel; range: (s: ArcTime) => string }) {
  return (
    <li>
      <div className="vf-history-head">
        <strong>{VERDICTS[label.verdict]}</strong>
        <time dateTime={label.at} title={dayjs(label.at).format("D MMM YYYY, HH:mm:ss")}>
          {dayjs(label.at).format("D MMM, HH:mm")}
        </time>
      </div>
      {label.classes.length > 0 && <div>{label.classes.map((c) => c.name).join(", ")}</div>}
      {label.segments.map((s) => (
        <div key={`${s.camera}-${s.start_ms}-${s.end_ms}`}>
          {CAMERAS[s.camera]} {range(s)}
        </div>
      ))}
      {label.note && <div className="vf-note-text">{label.note}</div>}
      <div className="vf-section-hint">{label.by}</div>
    </li>
  );
}
