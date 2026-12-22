import { CheckCircleFilled, ExportOutlined } from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import { App, Button, Checkbox, Empty, Modal, Spin, Tooltip, theme } from "antd";
import dayjs from "dayjs";
import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { Link } from "react-router-dom";
import {
  decideTraining,
  fetchTrainingCandidates,
  fetchTrainingCoverage,
  mediaUrl,
  refreshTraining,
  type CoverageRow,
  type TrainingCandidate,
  type TrainingCoverage,
  type TrainingPurpose,
  type TrainingTask,
} from "../api";
import { LabelStudioLogo } from "../components/LabelStudioMark";
import { PageHead } from "../components/ListPage";
import { useThemeMode } from "../main";
import { CLASS_DESCRIPTIONS, REVIEW_FIELDS } from "./verification/reviewFields";
import "./trainingData.css";

type Camera = "left" | "right";
const CAMERA_NAME: Record<Camera, string> = { left: "Left", right: "Right" };
const FALSE_ALARM = "false_alarm";
const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err));
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** Where an alarm is in the work: the tabs of the page. */
type Stage = "todo" | "waiting" | "boxed" | "test" | "aside";
const STAGES: { key: Stage; name: string; hint: string }[] = [
  { key: "todo", name: "To decide", hint: "Tick the alarms you want, then choose what to do with them below." },
  {
    key: "waiting",
    name: "Waiting for boxes",
    hint: "Sent to Label Studio. Open a clip to draw its boxes, then click refresh at the top.",
  },
  { key: "boxed", name: "Boxed", hint: "The boxes drawn in Label Studio are back in OACS." },
  { key: "test", name: "Testing", hint: "Kept aside to measure the AI. Never used to train it." },
  {
    key: "aside",
    name: "Held or skipped",
    hint: "Held until there are similar ones, or skipped. You can still send them, keep them for testing, or put them back.",
  },
];

function stageOf(c: TrainingCandidate): Stage {
  const pick = c.pick;
  if (!pick) return "todo";
  if (pick.purpose === "training") return pick.tasks.every((t) => t.boxes !== null) ? "boxed" : "waiting";
  if (pick.purpose === "test") return "test";
  return "aside";
}

/** The classes in the left column, grouped as on the Review tab. */
function groupsOf(rows: CoverageRow[]) {
  const byCode = new Map(rows.map((r) => [r.group, r]));
  const named = new Set(REVIEW_FIELDS.flatMap((f) => f.codes));
  const groups = REVIEW_FIELDS.map((f) => ({
    title: f.title,
    rows: f.codes.map((c) => byCode.get(c)).filter((r): r is CoverageRow => Boolean(r)),
  }));
  const others = rows.filter((r) => r.group !== FALSE_ALARM && !named.has(r.group));
  if (others.length) groups.push({ title: "Other classes", rows: others });
  const falseRow = byCode.get(FALSE_ALARM);
  if (falseRow) groups.push({ title: "False alarms", rows: [falseRow] });
  return groups.filter((g) => g.rows.length);
}

/** Admin → Training Data: which verified alarms the AI learns from, and their boxes. */
export function TrainingDataPage() {
  const { token } = theme.useToken();
  const { dark } = useThemeMode();
  const { message, modal } = App.useApp();
  const [coverage, setCoverage] = useState<TrainingCoverage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [group, setGroup] = useState<string | null>(null);
  const [stage, setStage] = useState<Stage>("todo");
  const [candidates, setCandidates] = useState<TrainingCandidate[] | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [sending, setSending] = useState<TrainingCandidate[] | null>(null);

  const loadCoverage = useCallback(async () => {
    try {
      const found = await fetchTrainingCoverage();
      setCoverage(found);
      setError(null);
      // Open the first class that has alarms to look at.
      setGroup((g) => g ?? (found.rows.find((r) => r.verified > 0) ?? found.rows[0])?.group ?? null);
    } catch (err) {
      setError(`Could not load the classes: ${errorText(err)}`);
    }
  }, []);

  // The class whose alarms are wanted now: an answer for another one arrived too late.
  const wanted = useRef<string | null>(null);
  const loadCandidates = useCallback(
    async (g: string, quiet = false) => {
      wanted.current = g;
      if (!quiet) setCandidates(null);
      try {
        const found = await fetchTrainingCandidates(g);
        if (wanted.current === g) setCandidates(found);
      } catch (err) {
        if (wanted.current !== g) return;
        setCandidates([]);
        message.error(`Could not load the alarms: ${errorText(err)}`);
      }
    },
    [message],
  );

  useEffect(() => void loadCoverage(), [loadCoverage]);
  useEffect(() => {
    setSelected([]);
    setStage("todo");
    if (group) void loadCandidates(group);
  }, [group, loadCandidates]);
  useEffect(() => setSelected([]), [stage]);

  const reload = async () => {
    await loadCoverage();
    if (group) await loadCandidates(group, true);
  };

  /** Records a decision for these alarms, then says what worked and what did not. */
  const decide = async (ids: string[], purpose: TrainingPurpose | "clear", cameras: Camera[] = []) => {
    setBusy(true);
    try {
      const outcome = await decideTraining(ids, purpose, cameras);
      const label = (id: string) => candidates?.find((c) => c.alarm_id === id)?.source_alarm_id ?? id;
      const done = outcome.done.length;
      if (done) {
        const what = {
          training: "sent to Label Studio",
          test: "kept for testing",
          hold: "held",
          skip: "skipped",
          clear: "put back to decide",
        }[purpose];
        message.success(`${plural(done, "alarm")} ${what}`);
      }
      if (outcome.failed.length) {
        modal.warning({
          title: `${plural(outcome.failed.length, "alarm")} not changed`,
          content: (
            <ul className="td-failures">
              {outcome.failed.map((f) => (
                <li key={f.alarm_id}>
                  <strong>Alarm {label(f.alarm_id)}:</strong> {f.message}
                </li>
              ))}
            </ul>
          ),
        });
      }
      setSelected([]);
      await reload();
    } catch (err) {
      message.error(`Could not save: ${errorText(err)}`);
    } finally {
      setBusy(false);
    }
  };

  const refresh = async () => {
    setRefreshing(true);
    try {
      const { changed } = await refreshTraining();
      message.success(changed ? `Boxes received for ${plural(changed, "clip")}` : "No new boxes in Label Studio yet");
      await reload();
    } catch (err) {
      message.error(`Could not reach Label Studio: ${errorText(err)}`);
    } finally {
      setRefreshing(false);
    }
  };

  const row = coverage?.rows.find((r) => r.group === group) ?? null;
  const targets = coverage?.targets;
  const counts = useMemo(() => {
    const n: Record<Stage, number> = { todo: 0, waiting: 0, boxed: 0, test: 0, aside: 0 };
    for (const c of candidates ?? []) n[stageOf(c)] += 1;
    return n;
  }, [candidates]);
  const shown = (candidates ?? []).filter((c) => stageOf(c) === stage);
  const chosen = shown.filter((c) => selected.includes(c.alarm_id));
  const selectable = stage === "todo" || stage === "aside";
  const toggle = (id: string) =>
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  const confirmTest = () =>
    modal.confirm({
      title: `Keep ${plural(chosen.length, "alarm")} for testing?`,
      content: "Test alarms measure the AI and are never used to train it. This cannot be changed later.",
      okText: "Keep for testing",
      onOk: () => decide(selected, "test"),
    });

  const surface: CSSProperties = { background: token.colorBgContainer, borderColor: token.colorBorderSecondary };
  const description =
    group === FALSE_ALARM
      ? "Verified false alarms with no class. They go to Label Studio with nothing to box, and teach the AI what not to flag."
      : group
        ? CLASS_DESCRIPTIONS[group]
        : undefined;

  return (
    <PageContainer pageHeaderRender={false}>
      <PageHead
        title="Training Data"
        section="Admin"
        lede="Choose the verified alarms the AI learns from. Send them to Label Studio to draw boxes, then get the boxes back here."
        extra={
          // Label Studio is where the boxes are drawn: its logo opens it, and refresh brings the
          // submitted boxes back here.
          <div className="td-ls" style={{ borderColor: token.colorBorderSecondary, background: token.colorBgContainer }}>
            <Tooltip title="Open Label Studio">
              <Button
                type="text"
                className="td-ls-open"
                aria-label="Open Label Studio"
                href={coverage?.label_studio_url}
                target="_blank"
                rel="noopener noreferrer"
                disabled={!coverage}
              >
                <LabelStudioLogo height={17} />
              </Button>
            </Tooltip>
            <span className="td-ls-divider" style={{ background: token.colorBorderSecondary }} />
            <Tooltip title="Get boxes from Label Studio">
              <Button type="text" icon={<RefreshIcon spinning={refreshing} />} disabled={refreshing} onClick={() => void refresh()}>
                Refresh
              </Button>
            </Tooltip>
          </div>
        }
      />

      {error ? (
        <div role="alert" className="td-card td-error" style={{ ...surface, color: token.colorError }}>
          {error}
          <Button size="small" onClick={() => void loadCoverage()}>
            Try again
          </Button>
        </div>
      ) : !coverage ? (
        <Spin style={{ display: "block", margin: "64px auto" }} />
      ) : (
        <div className={`td-layout${dark ? " td-dark" : ""}`}>
          {/* Left: every class, with how close it is to its target. */}
          <nav className="td-card td-nav" style={surface} aria-label="Classes">
            <div className="td-nav-head">
              <h2>Classes</h2>
            </div>
            {groupsOf(coverage.rows).map((g) => (
              <div key={g.title} className="td-nav-group">
                <div className="td-nav-title">{g.title}</div>
                {g.rows.map((r) => (
                  <ClassItem
                    key={r.group}
                    row={r}
                    target={r.group === FALSE_ALARM ? null : (targets?.training ?? null)}
                    on={r.group === group}
                    pick={() => setGroup(r.group)}
                  />
                ))}
              </div>
            ))}
          </nav>

          {/* Right: the chosen class's alarms, by stage. */}
          <section className="td-card td-main" style={surface} aria-live="polite">
            {row && (
              <>
                <header className="td-main-head">
                  <h2>
                    {row.colour && <span className="td-swatch" style={{ background: row.colour }} />}
                    {row.name}
                  </h2>
                  {description && <p>{description}</p>}
                  <dl className="td-stats">
                    <div>
                      <dt>Verified</dt>
                      <dd>{row.verified}</dd>
                    </div>
                    <div>
                      <dt>For training</dt>
                      <dd>
                        {row.training}
                        {row.group !== FALSE_ALARM && <span> of {targets?.training}</span>}
                      </dd>
                    </div>
                    <div>
                      <dt>Boxed</dt>
                      <dd>{row.boxed}</dd>
                    </div>
                    <div>
                      <dt>For testing</dt>
                      <dd>
                        {row.test}
                        {row.group !== FALSE_ALARM && <span> of {targets?.test}</span>}
                      </dd>
                    </div>
                  </dl>
                </header>

                <div className="td-tabs" role="tablist" aria-label="Stage">
                  {STAGES.map((s) => (
                    <button
                      key={s.key}
                      type="button"
                      role="tab"
                      aria-selected={stage === s.key}
                      className="td-tab"
                      onClick={() => setStage(s.key)}
                    >
                      {s.name}
                      <span className="td-tab-count">{candidates ? counts[s.key] : "–"}</span>
                    </button>
                  ))}
                </div>
                <p className="td-hint">{STAGES.find((s) => s.key === stage)?.hint}</p>

                {candidates === null ? (
                  <Spin style={{ display: "block", margin: "48px auto" }} />
                ) : shown.length === 0 ? (
                  <Empty
                    className="td-empty"
                    image={Empty.PRESENTED_IMAGE_SIMPLE}
                    description={
                      candidates.length === 0
                        ? "No verified alarms here yet. Alarms appear once someone reviews them on the Review tab."
                        : `Nothing in ${STAGES.find((s) => s.key === stage)?.name}.`
                    }
                  />
                ) : (
                  <div className="td-grid">
                    {shown.map((c) => (
                      <AlarmCard
                        key={c.alarm_id}
                        candidate={c}
                        selectable={selectable}
                        on={selected.includes(c.alarm_id)}
                        toggle={() => toggle(c.alarm_id)}
                      />
                    ))}
                  </div>
                )}

                {selectable && selected.length > 0 && (
                  <div className="td-bar-actions" style={{ background: token.colorBgElevated, borderColor: token.colorBorderSecondary }}>
                    <span className="td-bar-count">
                      {plural(selected.length, "alarm")} selected
                      <Button type="link" size="small" onClick={() => setSelected([])}>
                        Clear selection
                      </Button>
                    </span>
                    <div className="td-bar-buttons">
                      <Button disabled={busy} onClick={() => void decide(selected, stage === "aside" ? "clear" : "skip")}>
                        {stage === "aside" ? "Put back to decide" : "Skip"}
                      </Button>
                      {stage === "todo" && (
                        <Tooltip title="Unusual: wait until there are about 8–10 similar ones">
                          <Button disabled={busy} onClick={() => void decide(selected, "hold")}>
                            Hold
                          </Button>
                        </Tooltip>
                      )}
                      <Button disabled={busy} onClick={confirmTest}>
                        Keep for testing
                      </Button>
                      <Button type="primary" disabled={busy} onClick={() => setSending(chosen)}>
                        Send to Label Studio
                      </Button>
                    </div>
                  </div>
                )}
              </>
            )}
          </section>
        </div>
      )}

      <SendModal
        alarms={sending}
        busy={busy}
        onCancel={() => setSending(null)}
        onSend={async (cameras) => {
          await decide((sending ?? []).map((c) => c.alarm_id), "training", cameras);
          setSending(null);
        }}
      />
    </PageContainer>
  );
}

/** Two arrows chasing each other, in the sidebar's thin rounded style; turns while it works. */
function RefreshIcon({ spinning }: { spinning: boolean }) {
  return (
    <svg
      className={spinning ? "td-spin" : undefined}
      width={15}
      height={15}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8" />
      <path d="M21 3v5h-5" />
      <path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16" />
      <path d="M8 16H3v5" />
    </svg>
  );
}

/** One class in the left column: its name, and its count against the target. */
function ClassItem({ row, target, on, pick }: { row: CoverageRow; target: number | null; on: boolean; pick: () => void }) {
  const { token } = theme.useToken();
  const done = target !== null && row.training >= target;
  return (
    <button type="button" className="td-item" aria-current={on || undefined} onClick={pick}>
      <span className="td-item-top">
        <span className="td-swatch" style={{ background: row.colour ?? token.colorTextQuaternary }} />
        <span className="td-item-name">{row.name}</span>
        <span className="td-item-count">
          {target === null ? `${row.training} sent` : `${row.training}/${target}`}
          {done && <CheckCircleFilled style={{ color: token.colorSuccess, marginLeft: 4 }} aria-label="Target reached" />}
        </span>
      </span>
      {target !== null && (
        <span className="td-progress" style={{ background: token.colorFillSecondary }}>
          <span style={{ width: `${Math.min(100, (row.training / target) * 100)}%`, background: done ? token.colorSuccess : token.colorPrimary }} />
        </span>
      )}
    </button>
  );
}

/** One alarm: both cameras' images, what it was verified as, and where it is in the work. */
function AlarmCard({
  candidate: c,
  selectable,
  on,
  toggle,
}: {
  candidate: TrainingCandidate;
  selectable: boolean;
  on: boolean;
  toggle: () => void;
}) {
  const { token } = theme.useToken();
  const track = c.track === "UP" ? "Up track" : c.track === "DN" ? "Down track" : c.track;
  const facts = [track, c.speed !== null && `${Number(c.speed)} km/h`].filter(Boolean).join(" · ");
  return (
    <article
      className={`td-alarm${selectable ? " td-alarm-pick" : ""}`}
      aria-selected={selectable ? on : undefined}
      onClick={selectable ? toggle : undefined}
      style={{ borderColor: on ? token.colorPrimary : token.colorBorderSecondary, background: on ? token.colorPrimaryBg : token.colorBgContainer }}
    >
      <div className="td-images">
        {(["left", "right"] as const).map((cam) => (
          <figure key={cam}>
            {c.images[cam] ? (
              <img src={mediaUrl(c.images[cam])} alt={`${CAMERA_NAME[cam]} camera`} loading="lazy" />
            ) : (
              <span className="td-noimage">No image</span>
            )}
            <figcaption>
              {CAMERA_NAME[cam]}
              {!c.videos.includes(cam) && " · no video"}
            </figcaption>
          </figure>
        ))}
        {selectable && (
          <Checkbox
            className="td-check"
            checked={on}
            onClick={(e) => e.stopPropagation()}
            onChange={toggle}
            aria-label={`Select alarm ${c.source_alarm_id}`}
          />
        )}
      </div>
      <div className="td-alarm-body">
        <div className="td-alarm-title">
          <strong>Alarm {c.source_alarm_id}</strong>
          <Link to={`/verify/${c.alarm_id}`} onClick={(e) => e.stopPropagation()}>
            Review
          </Link>
        </div>
        <div className="td-muted">{dayjs(c.occurred_at).format("D MMM YYYY, HH:mm")}</div>
        {c.fault_section && <div>{c.fault_section.replace(/\s+-\s+/, " → ")}</div>}
        {facts && <div className="td-muted">{facts}</div>}
        <div className="td-verdict">
          <span className={c.verdict === "true_alarm" ? "td-tag td-tag-true" : "td-tag"}>
            {c.verdict === "true_alarm" ? "True alarm" : "False alarm"}
          </span>
          {c.classes.join(", ")}
        </div>
        {c.segments.length > 0 && <div className="td-muted">{plural(c.segments.length, "arc")} marked</div>}
        <Status candidate={c} />
      </div>
    </article>
  );
}

function Status({ candidate }: { candidate: TrainingCandidate }) {
  const pick = candidate.pick;
  if (!pick) return null;
  const by = `${pick.decided_by}, ${dayjs(pick.decided_at).format("D MMM HH:mm")}`;
  if (pick.purpose !== "training") {
    const what = { test: "Kept for testing", hold: "Held", skip: "Skipped" }[pick.purpose];
    return (
      <div className="td-status">
        {what} <span className="td-muted">by {by}</span>
      </div>
    );
  }
  return (
    <div className="td-status">
      {pick.tasks.map((t) => (
        <TaskLink key={t.task_id} task={t} />
      ))}
      <span className="td-muted">Sent by {by}</span>
    </div>
  );
}

/** One camera's task: whether its boxes are in, and a link to it in Label Studio. */
function TaskLink({ task }: { task: TrainingTask }) {
  const { token } = theme.useToken();
  const state =
    task.boxes === null
      ? "draw boxes"
      : task.boxes === 0
        ? "submitted, no box"
        : `${plural(task.boxes, "box")}: ${task.box_classes.join(", ")}`;
  return (
    <a
      href={task.url}
      target="_blank"
      rel="noopener noreferrer"
      className="td-task"
      onClick={(e) => e.stopPropagation()}
    >
      <span className="td-dot" style={{ background: task.boxes === null ? token.colorWarning : token.colorSuccess }} />
      {CAMERA_NAME[task.camera]} camera: {state}
      <ExportOutlined aria-label="Opens in Label Studio" />
    </a>
  );
}

/** Choose the cameras, see exactly what will go, then send. */
function SendModal({
  alarms,
  onCancel,
  onSend,
  busy,
}: {
  alarms: TrainingCandidate[] | null;
  onCancel: () => void;
  onSend: (cameras: Camera[]) => Promise<void>;
  busy: boolean;
}) {
  const [cameras, setCameras] = useState<Camera[]>([]);
  useEffect(() => setCameras([]), [alarms]);
  const list = alarms ?? [];
  const missing = (c: TrainingCandidate) => cameras.filter((cam) => !c.videos.includes(cam));
  const clips = list.reduce((n, c) => n + cameras.filter((cam) => c.videos.includes(cam)).length, 0);
  return (
    <Modal
      open={alarms !== null}
      title={`Send ${plural(list.length, "alarm")} to Label Studio`}
      okText={clips ? `Send ${plural(clips, "clip")}` : "Send"}
      okButtonProps={{ disabled: !cameras.length, loading: busy }}
      onOk={() => void onSend(cameras)}
      onCancel={onCancel}
      destroyOnHidden
    >
      <p className="td-modal-label">Which cameras?</p>
      <Checkbox.Group
        value={cameras}
        onChange={(v) => setCameras(v as Camera[])}
        options={[
          { label: "Left camera", value: "left" },
          { label: "Right camera", value: "right" },
        ]}
      />
      <p className="td-modal-label">What will be sent</p>
      <ul className="td-send-list">
        {list.map((c) => (
          <li key={c.alarm_id}>
            <strong>Alarm {c.source_alarm_id}</strong>
            <span>
              {cameras.length
                ? cameras.map((cam) => `${CAMERA_NAME[cam]}${c.videos.includes(cam) ? "" : " (no video)"}`).join(", ")
                : "Choose the cameras"}
            </span>
            {missing(c).length > 0 && <em>Not sent: it has no {missing(c).join(" or ")} video.</em>}
          </li>
        ))}
      </ul>
      <p className="td-modal-note">
        Each camera becomes one task in Label Studio, with the whole clip. Sending is final: these alarms cannot later be
        kept for testing.
      </p>
    </Modal>
  );
}
