import {
  CheckCircleFilled,
  CheckOutlined,
  CloseCircleFilled,
  CloseOutlined,
  ExportOutlined,
  StepBackwardOutlined,
  StepForwardOutlined,
  WarningOutlined,
} from "@ant-design/icons";
import { Button, Image, Input, Select, Tooltip, theme } from "antd";
import dayjs from "dayjs";
import type { EventView } from "../../api";
import { ReadOnly } from "../../components/ReadOnly";
import { modelArcText } from "../../constants";
import { LabelStudioProjectSelect } from "../../components/LabelStudioProjectSelect";
import type { useLabelStudioProjects } from "../../hooks/useLabelStudioProjects";
import { nearestAvailableFrameIndex } from "./availableVideoFrames";
import { fmtTimelineMs } from "./fmt";
import { CLASSES, cls, type Det, type UiSide as Side } from "./mapEventToDetections";
import { Pill, SIDE_COLOR } from "./VerificationSection";

type LabelStudio = ReturnType<typeof useLabelStudioProjects>;

const KIND_NAME: Record<Det["kind"], string> = { ai: "AI detection", human: "Reviewer label", staged: "New label, not saved" };

/* ---- The selected detection -------------------------------------------------------------- */

export interface DetectionPanelProps {
  /** Without it, verdicts and saved labels are read-only. */
  canReview: boolean;
  selected: Det;
  saving: boolean;
  setSelectedId: (id: string | null) => void;
  taskUrl: (taskId: number | null) => string | null;
  setStaged: React.Dispatch<React.SetStateAction<Det[]>>;
  setDetections: React.Dispatch<React.SetStateAction<Det[]>>;
  inspectorPreviewUrl: string | null;
  inspectorTimelineMs: number;
  inspVideoFrame: number;
  inspectorSegmentFrames: { timelineMs: number; frameIndex: number; videoMs: number }[];
  sideTime: Record<Side, number>;
  stepInspectorFrame: (dir: number) => void;
  vlmRun: boolean;
  vlmEvidenceFor: (d: Det) => string;
  setVerdict: (d: Det, v: "correct" | "incorrect") => Promise<void>;
  revertIncorrect: (d: Det) => void;
  restageSaved: (d: Det) => void;
  deleteSaved: (d: Det) => void;
}

/** What the reviewer picked on the timeline, and what they can do with it. */
export function DetectionPanel(props: DetectionPanelProps) {
  const {
    canReview,
    selected,
    saving,
    setSelectedId,
    taskUrl,
    setStaged,
    setDetections,
    inspectorPreviewUrl,
    inspVideoFrame,
    inspectorSegmentFrames,
    sideTime,
    stepInspectorFrame,
    vlmRun,
    vlmEvidenceFor,
    setVerdict,
    revertIncorrect,
    restageSaved,
    deleteSaved,
  } = props;
  const { token } = theme.useToken();
  const c = cls(selected.classId);
  const atFrame = nearestAvailableFrameIndex(inspectorSegmentFrames, sideTime[selected.side]);

  return (
    <div className="vf-det">
      <div className="vf-det-head">
        <span className="vf-swatch" style={{ background: c.color, width: 12, height: 12 }} />
        <div style={{ minWidth: 0 }}>
          <div className="vf-det-class">{c.name}</div>
          <div className="vf-section-hint" style={{ fontVariantNumeric: "tabular-nums" }}>
            {KIND_NAME[selected.kind]} · <span style={{ color: SIDE_COLOR[selected.side] }}>●</span>{" "}
            {selected.side === "L" ? "left" : "right"} · {fmtTimelineMs(selected.start)}–{fmtTimelineMs(selected.end)}
          </div>
        </div>
        <Button
          size="small"
          type="text"
          icon={<CloseOutlined />}
          aria-label="Deselect"
          style={{ marginLeft: "auto" }}
          onClick={() => setSelectedId(null)}
        />
      </div>

      {selected.kind === "staged" && (
        <div style={{ display: "flex", gap: 8 }}>
          <Select
            value={selected.classId}
            onChange={(v) => setStaged((prev) => prev.map((x) => (x.id === selected.id ? { ...x, classId: v } : x)))}
            style={{ flex: 1, minWidth: 0 }}
            options={CLASSES.map((k) => ({ value: k.id, label: k.name }))}
          />
          <Button
            danger
            onClick={() => {
              setStaged((prev) => prev.filter((x) => x.id !== selected.id));
              setSelectedId(null);
            }}
          >
            Remove
          </Button>
        </div>
      )}

      {selected.kind === "human" && (
        <div style={{ display: "flex", gap: 8 }}>
          {selected.lsTaskId ? (
            <Button
              icon={<ExportOutlined />}
              href={taskUrl(selected.lsTaskId) ?? undefined}
              target="_blank"
              disabled={!taskUrl(selected.lsTaskId)}
            >
              LS #{selected.lsTaskId}
            </Button>
          ) : selected.pendingSync ? (
            <span className="vf-section-hint" style={{ alignSelf: "center" }}>
              ⟳ Syncing
            </span>
          ) : null}
          <div style={{ marginLeft: "auto" }}>
            <ReadOnly allowed={canReview}>
              <div style={{ display: "flex", gap: 8 }}>
                <Button onClick={() => restageSaved(selected)}>Edit</Button>
                <Button danger onClick={() => deleteSaved(selected)}>
                  Delete
                </Button>
              </div>
            </ReadOnly>
          </div>
        </div>
      )}

      {selected.kind === "ai" && (
        <>
          {inspectorPreviewUrl && (
            <div className="vf-det-preview">
              <Image
                key={`${selected.id}-${inspVideoFrame}-${props.inspectorTimelineMs}`}
                src={inspectorPreviewUrl}
                alt="Detected frame"
                preview={{ src: inspectorPreviewUrl, mask: "Zoom" }}
              />
            </div>
          )}
          <div className="vf-det-stats">
            <span>
              Spark <strong>{((selected.baseConf ?? 0) * 100).toFixed(0)}%</strong>
            </span>
            {selected.tierConf ? (
              <span>
                Tier <strong>{(selected.tierConf * 100).toFixed(0)}%</strong>
              </span>
            ) : null}
            <span>
              <strong>{Math.round(selected.end - selected.start)}</strong> ms
            </span>
            {inspectorSegmentFrames.length > 0 && (
              <span className="vf-det-step">
                <Button
                  size="small"
                  type="text"
                  icon={<StepBackwardOutlined />}
                  aria-label="Previous detected frame"
                  disabled={atFrame <= 0}
                  onClick={() => stepInspectorFrame(-1)}
                />
                <span style={{ fontVariantNumeric: "tabular-nums" }}>Frame {inspVideoFrame}</span>
                <Button
                  size="small"
                  type="text"
                  icon={<StepForwardOutlined />}
                  aria-label="Next detected frame"
                  disabled={atFrame >= inspectorSegmentFrames.length - 1}
                  onClick={() => stepInspectorFrame(1)}
                />
              </span>
            )}
          </div>

          {vlmRun && c.spark && (
            <div className="vf-section-hint" style={{ marginBottom: 10 }}>
              <Pill color={selected.vlm === "holds" ? token.colorSuccess : token.colorError}>
                AI Validation: {selected.vlm === "holds" ? "holds" : "does not hold"}
              </Pill>{" "}
              {vlmEvidenceFor(selected) ||
                modelArcText(selected.vlm === "holds" ? true : selected.vlm === "notholds" ? false : null)}
            </div>
          )}

          <ReadOnly allowed={canReview}>
            {!selected.verdict ? (
              <div className="vf-verdict-row">
                <Button
                  color="green"
                  variant="solid"
                  icon={<CheckOutlined />}
                  loading={saving}
                  onClick={() => void setVerdict(selected, "correct")}
                >
                  Correct
                </Button>
                <Button danger icon={<CloseOutlined />} loading={saving} onClick={() => void setVerdict(selected, "incorrect")}>
                  Incorrect
                </Button>
              </div>
            ) : selected.verdict === "correct" ? (
              <div className="vf-verdict-done" style={{ background: `${token.colorSuccess}14`, color: token.colorSuccess }}>
                <CheckCircleFilled />
                Marked correct
                <Button
                  size="small"
                  type="text"
                  style={{ marginLeft: "auto" }}
                  onClick={() => setDetections((prev) => prev.map((x) => (x.id === selected.id ? { ...x, verdict: null } : x)))}
                >
                  Undo
                </Button>
              </div>
            ) : (
              <div className="vf-verdict-done" style={{ background: `${token.colorError}14`, color: token.colorError }}>
                <CloseCircleFilled />
                Marked incorrect{selected.pendingSync ? " · syncing" : ""}
                <span style={{ marginLeft: "auto", display: "inline-flex", gap: 4 }}>
                  {selected.lsTaskId && (
                    <Button
                      size="small"
                      type="text"
                      icon={<ExportOutlined />}
                      href={taskUrl(selected.lsTaskId) ?? undefined}
                      target="_blank"
                      disabled={!taskUrl(selected.lsTaskId)}
                    >
                      #{selected.lsTaskId}
                    </Button>
                  )}
                  <Button size="small" type="text" danger onClick={() => revertIncorrect(selected)}>
                    Revert
                  </Button>
                </span>
              </div>
            )}
          </ReadOnly>
        </>
      )}
    </div>
  );
}

/* ---- Label Studio: where incorrect detections go, and the jobs sent ---------------------------- */

export function LabelStudioPanel({
  canReview,
  labelStudio,
  lsJobs,
  taskUrl,
}: {
  canReview: boolean;
  labelStudio: LabelStudio;
  lsJobs: Det[];
  taskUrl: (taskId: number | null) => string | null;
}) {
  const { token } = theme.useToken();
  const catalog = labelStudio.catalog;
  // Not set up, or no projects: one quiet line, with the details on hover.
  if (catalog && !catalog.projects.length) {
    return (
      <Tooltip
        title={`No Label Studio projects found${catalog.error ? `: ${catalog.error}` : ""}. Run .venv-labelstudio/bin/python ai/scripts/setup_labelstudio_mtr_demo_project.py and restart the OACS server.`}
      >
        <div className="vf-ls-off">
          <WarningOutlined style={{ color: token.colorWarning }} />
          Label Studio is not set up, so incorrect detections cannot be sent.
        </div>
      </Tooltip>
    );
  }
  return (
    <div>
      <ReadOnly allowed={canReview}>
        <LabelStudioProjectSelect size="small" value={labelStudio.projectId} onChange={labelStudio.setProjectId} />
      </ReadOnly>
      {lsJobs.length > 0 && (
        <div className="vf-jobs" style={{ marginTop: 8 }}>
          {lsJobs.map((d) => (
            <button
              key={d.id}
              type="button"
              className="vf-job"
              onClick={() => {
                const href = taskUrl(d.lsTaskId);
                if (href) window.open(href, "_blank", "noopener");
              }}
            >
              <span className="vf-swatch" style={{ background: cls(d.classId).color }} />
              <span>{cls(d.classId).name}</span>
              <span className="vf-job-meta">
                {d.side} · {fmtTimelineMs(d.start)}
              </span>
              <span style={{ marginLeft: "auto" }} className="vf-job-meta">
                {d.pendingSync ? "⟳ queued" : `#${d.lsTaskId}`}
              </span>
              <ExportOutlined style={{ color: token.colorTextTertiary }} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/* ---- Notes ---------------------------------------------------------------------------------- */

export function NotesPanel({
  canReview,
  event,
  commentText,
  setCommentText,
  handleComment,
}: {
  canReview: boolean;
  event: EventView;
  commentText: string;
  setCommentText: (t: string) => void;
  handleComment: () => Promise<void>;
}) {
  return (
    <div>
      {event.comments.length === 0 ? (
        <div className="vf-section-hint" style={{ marginBottom: 10 }}>
          No notes on this alarm yet.
        </div>
      ) : (
        <div className="vf-notes">
          {event.comments.map((c) => (
            <div key={c.comment_id} className="vf-note">
              <span className="vf-avatar">{initials(c.author)}</span>
              <div style={{ minWidth: 0 }}>
                <div className="vf-note-author">
                  {c.author}
                  <span title={dayjs(c.created_at).format("D MMM YYYY, HH:mm")}>{dayjs(c.created_at).format("D MMM, HH:mm")}</span>
                </div>
                <div className="vf-note-text">{c.text}</div>
              </div>
            </div>
          ))}
        </div>
      )}
      <ReadOnly allowed={canReview}>
        <Input.TextArea
          value={commentText}
          onChange={(e) => setCommentText(e.target.value)}
          onPressEnter={(e) => {
            if (!e.shiftKey) {
              e.preventDefault();
              void handleComment();
            }
          }}
          placeholder="Add a note…"
          autoSize={{ minRows: 2, maxRows: 6 }}
        />
        <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 8 }}>
          <Button size="small" type="primary" disabled={!commentText.trim()} onClick={() => void handleComment()}>
            Add note
          </Button>
        </div>
      </ReadOnly>
    </div>
  );
}

/** "Wong Ka Ho" -> "WK". */
function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (!words.length) return "?";
  return (words.length === 1 ? words[0].slice(0, 2) : words[0][0] + words[1][0]).toUpperCase();
}
