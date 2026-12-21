import {
  CheckCircleFilled,
  CheckOutlined,
  CloseCircleFilled,
  CloseOutlined,
  ExportOutlined,
  LinkOutlined,
  SendOutlined,
  StepBackwardOutlined,
  StepForwardOutlined,
} from "@ant-design/icons";
import {
  Button,
  Card,
  Col,
  Image,
  Input,
  Segmented,
  Select,
  Space,
  Tag,
  theme,
  Tooltip,
  Typography,
} from "antd";
import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import dayjs from "dayjs";
import type { Comment, EventView } from "../../api";
import { useReviewer } from "../../main";
import { modelArcText } from "../../constants";
import { LabelStudioProjectSelect } from "../../components/LabelStudioProjectSelect";
import type { useLabelStudioProjects } from "../../hooks/useLabelStudioProjects";
import { nearestAvailableFrameIndex } from "./availableVideoFrames";
import { fmtTimelineMs } from "./fmt";
import { CLASSES, cls, type Det, type UiSide as Side } from "./mapEventToDetections";

type LabelStudio = ReturnType<typeof useLabelStudioProjects>;

export interface VerificationInspectorColumnProps {
  event: EventView;
  dark: boolean;
  labelStudio: LabelStudio;
  saving: boolean;
  selected: Det | null;
  setSelectedId: (id: string | null) => void;
  lsJobs: Det[];
  /** Every detection on both cameras, so the Inspector can switch between them. */
  detections: Det[];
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
  saveStagedBar: (d: Det) => Promise<void>;
  commentText: string;
  setCommentText: (t: string) => void;
  handleComment: () => Promise<void>;
}

/** A row of even cells, each a small label over a value. Used for times and for confidence. */
function FactGrid({ cells, large = false }: { cells: [string, string][]; large?: boolean }) {
  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: `repeat(${cells.length}, 1fr)`,
        border: "1px solid rgba(128, 128, 128, 0.22)",
        borderRadius: 8,
      }}
    >
      {cells.map(([label, value], i) => (
        <div
          key={label}
          style={{
            padding: large ? "10px 12px" : "8px 10px",
            borderLeft: i ? "1px solid rgba(128, 128, 128, 0.22)" : undefined,
            minWidth: 0,
          }}
        >
          <div style={{ fontSize: 11.5, color: "#8c8c8c", lineHeight: "16px" }}>{label}</div>
          <div
            style={{
              fontSize: large ? 22 : 14,
              fontWeight: 600,
              lineHeight: large ? "30px" : "20px",
              whiteSpace: "nowrap",
              fontVariantNumeric: "tabular-nums",
            }}
          >
            {value}
          </div>
        </div>
      ))}
    </div>
  );
}

/** Start / end / duration as three even cells, so the times never wrap across lines. */
function TimeFacts({ start, end }: { start: number; end: number }) {
  return (
    <div style={{ marginBottom: 8 }}>
      <FactGrid
        cells={[
          ["Start", fmtTimelineMs(start)],
          ["End", fmtTimelineMs(end)],
          ["Duration", `${Math.round(end - start)} ms`],
        ]}
      />
    </div>
  );
}

/** Soft, stable hue for a person's avatar, taken from their name. */
function avatarHue(name: string) {
  const hues = [210, 170, 28, 270, 335, 120];
  let h = 0;
  for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return hues[h % hues.length];
}

/** Comments as a light conversation: a pastel avatar, "name · time", then plain text lines. No boxes around messages. */
function CommentChat({
  comments,
  me,
  text,
  setText,
  onSend,
}: {
  comments: Comment[];
  me: string;
  text: string;
  setText: (t: string) => void;
  onSend: () => void;
}) {
  const { token } = theme.useToken();
  const listRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [comments.length]);
  const canSend = !!text.trim();

  return (
    <div>
      <div ref={listRef} style={{ maxHeight: 300, overflowY: "auto", padding: "4px 2px 8px" }}>
        {comments.length === 0 ? (
          <div style={{ textAlign: "center", padding: "18px 0 10px", color: token.colorTextTertiary, fontSize: 13 }}>
            <div style={{ fontSize: 26, lineHeight: "32px" }}>💬</div>
            No comments yet
          </div>
        ) : (
          comments.map((c, i) => {
            const mine = !!me && c.author === me;
            const t = dayjs(c.created_at);
            const prev = comments[i - 1];
            // Messages from the same person within 5 minutes share one avatar and header.
            const grouped =
              !!prev && prev.author === c.author && t.isValid() && Math.abs(t.diff(dayjs(prev.created_at), "minute")) < 5;
            const hue = avatarHue(c.author);
            return (
              <div key={c.comment_id} style={{ display: "flex", gap: 10, marginTop: i === 0 ? 0 : grouped ? 3 : 10 }}>
                <div style={{ width: 32, flexShrink: 0 }}>
                  {!grouped && (
                    <div
                      style={{
                        width: 32,
                        height: 32,
                        borderRadius: "50%",
                        background: `hsl(${hue} 85% 92%)`,
                        color: `hsl(${hue} 60% 38%)`,
                        fontSize: 12.5,
                        fontWeight: 700,
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                      }}
                    >
                      {c.author.slice(0, 2).toUpperCase()}
                    </div>
                  )}
                </div>
                <div
                  style={{
                    minWidth: 0,
                    flex: 1,
                    paddingBottom: i < comments.length - 1 ? 3 : 0,
                    borderBottom: i < comments.length - 1 ? `1px solid ${token.colorBorderSecondary}` : undefined,
                  }}
                >
                  {!grouped && (
                    <div style={{ display: "flex", alignItems: "baseline", gap: 8, lineHeight: "20px" }}>
                      <span style={{ fontSize: 13.5, fontWeight: 600, color: token.colorText }}>
                        {c.author}
                        {mine && <span style={{ fontWeight: 400, color: token.colorTextTertiary }}> (you)</span>}
                      </span>
                      {t.isValid() && (
                        <span style={{ fontSize: 11.5, color: token.colorTextQuaternary }}>{t.format("D MMM, HH:mm")}</span>
                      )}
                    </div>
                  )}
                  <div
                    style={{
                      fontSize: 14,
                      lineHeight: "21px",
                      color: token.colorText,
                      wordBreak: "break-word",
                      padding: "1px 0",
                    }}
                  >
                    {c.text}
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 6,
          marginTop: 8,
          padding: "5px 5px 5px 16px",
          borderRadius: 24,
          background: token.colorFillTertiary,
        }}
      >
        <Input
          variant="borderless"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onPressEnter={onSend}
          placeholder="Say something…"
          style={{ padding: 0 }}
        />
        <Button
          type={canSend ? "primary" : "text"}
          shape="circle"
          aria-label="Send comment"
          icon={<SendOutlined />}
          disabled={!canSend}
          onClick={onSend}
        />
      </div>
    </div>
  );
}

export function VerificationInspectorColumn(props: VerificationInspectorColumnProps) {
  const {
    event,
    selected,
    setSelectedId,
    lsJobs,
    detections,
    taskUrl,
    setStaged,
    setDetections,
    inspectorPreviewUrl,
    inspVideoFrame,
    inspectorSegmentFrames,
    sideTime,
    stepInspectorFrame,
    labelStudio,
    saving,
    vlmRun,
    vlmEvidenceFor,
    setVerdict,
    revertIncorrect,
    restageSaved,
    deleteSaved,
    saveStagedBar,
    commentText,
    setCommentText,
    handleComment,
  } = props;

  // Arriving from the queue's Notes icon (?focus=comments): scroll to the
  // Comments card and highlight it for a few seconds, then let it fade back.
  const { search } = useLocation();
  const commentsRef = useRef<HTMLDivElement>(null);
  const [flashComments, setFlashComments] = useState(false);
  const { reviewer } = useReviewer();
  const { token } = theme.useToken();
  // Which camera tab is showing. It follows the selected detection unless you click the other camera.
  const [camView, setCamView] = useState<Side | null>(null);
  useEffect(() => setCamView(null), [selected?.id]);
  const detsOn = (side: Side) => detections.filter((d) => d.side === side && d.kind !== "staged");
  useEffect(() => {
    if (new URLSearchParams(search).get("focus") !== "comments") return;
    const start = window.setTimeout(() => {
      commentsRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
      setFlashComments(true);
    }, 350);
    const stop = window.setTimeout(() => setFlashComments(false), 3600);
    return () => {
      window.clearTimeout(start);
      window.clearTimeout(stop);
    };
  }, [search, event.event_id]);

  return (
    <Col xs={24} lg={8}>
      <Card
        size="small"
        title={
          selected
            ? `Inspector — ${selected.kind === "ai" ? "AI Detection" : selected.kind === "human" ? "Human Label" : "Staged"}`
            : "Inspector"
        }
        style={{ marginBottom: 12 }}
        extra={
          selected ? (
            <Button size="small" type="text" icon={<CloseOutlined />} onClick={() => setSelectedId(null)} />
          ) : null
        }
      >
        {!selected ? (
          <div>
            <Typography.Text strong style={{ fontSize: 12 }}>
              Label Studio jobs ({lsJobs.length})
            </Typography.Text>
            <div style={{ marginTop: 6 }}>
              {lsJobs.length ? (
                lsJobs.map((d) => (
                  <div
                    key={d.id}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 8,
                      padding: "4px 6px",
                      borderRadius: 6,
                      fontSize: 12,
                      cursor: "pointer",
                    }}
                    onClick={() => {
                      const href = taskUrl(d.lsTaskId);
                      if (href) window.open(href, "_blank");
                    }}
                  >
                    <Tag color="blue">{d.pendingSync ? "⟳ queued" : `LS #${d.lsTaskId}`}</Tag>
                    <span>{cls(d.classId).name}</span>
                    <span style={{ color: "#8c8c8c" }}>
                      {d.side} · {fmtTimelineMs(d.start)}–{fmtTimelineMs(d.end)}
                    </span>
                    <Button size="small" type="text" icon={<LinkOutlined />} style={{ marginLeft: "auto" }} />
                  </div>
                ))
              ) : (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  No Label Studio jobs.
                </Typography.Text>
              )}
            </div>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <Segmented
              block
              value={camView ?? selected.side}
              onChange={(val) => {
                const side = val as Side;
                const first = detsOn(side)[0];
                if (side === selected.side) setCamView(null);
                else if (first) {
                  setSelectedId(first.id);
                  setCamView(null);
                } else setCamView(side);
              }}
              options={(["L", "R"] as Side[]).map((side) => ({
                value: side,
                label: `${side === "L" ? "Left" : "Right"} camera · ${detsOn(side).length}`,
              }))}
            />
            {camView && camView !== selected.side && (
              <div style={{ textAlign: "center", padding: "14px 0 6px", color: token.colorTextTertiary, fontSize: 13 }}>
                No detection on the {camView === "L" ? "left" : "right"} camera
              </div>
            )}
            <div
              style={{
                display: camView && camView !== selected.side ? "none" : "flex",
                flexDirection: "column",
                gap: 12,
              }}
            >
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <Tag
                style={{
                  background: cls(selected.classId).color,
                  color: selected.classId === "yellow" ? "#000" : "#fff",
                  border: "none",
                  margin: 0,
                  fontSize: 12,
                }}
              >
                {cls(selected.classId).name}
              </Tag>
              <Typography.Text type="secondary" style={{ marginLeft: "auto", fontSize: 12 }}>
                {selected.side === "L" ? "Left Camera" : "Right Camera"}
              </Typography.Text>
            </div>
            {selected.kind === "staged" ? (
              <>
                <TimeFacts start={selected.start} end={selected.end} />
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <Select
                    value={selected.classId}
                    onChange={(v) =>
                      setStaged((prev) => prev.map((x) => (x.id === selected.id ? { ...x, classId: v } : x)))
                    }
                    style={{ width: "100%" }}
                    options={CLASSES.map((c) => ({ value: c.id, label: c.name }))}
                  />
                  <div style={{ display: "flex", gap: 8 }}>
                    <Button
                      type="primary"
                      icon={<CheckOutlined />}
                      loading={saving}
                      onClick={() => void saveStagedBar(selected)}
                    >
                      Save bar
                    </Button>
                    <Button
                      danger
                      icon={<CloseOutlined />}
                      onClick={() => {
                        setStaged((prev) => prev.filter((x) => x.id !== selected.id));
                        setSelectedId(null);
                      }}
                    >
                      Delete
                    </Button>
                  </div>
                </div>
              </>
            ) : selected.kind === "human" ? (
              <>
                <TimeFacts start={selected.start} end={selected.end} />
                {selected.lsTaskId ? (
                  <Button
                    block
                    icon={<LinkOutlined />}
                    href={taskUrl(selected.lsTaskId) ?? undefined}
                    target="_blank"
                    disabled={!taskUrl(selected.lsTaskId)}
                  >
                    Label Studio task #{selected.lsTaskId}
                  </Button>
                ) : selected.pendingSync ? (
                  <div style={{ textAlign: "center" }}>
                    <Tag>⟳ pending sync</Tag>
                  </div>
                ) : null}
                <Space>
                  <Button onClick={() => restageSaved(selected)}>Edit (re-stage)</Button>
                  <Button danger icon={<CloseOutlined />} onClick={() => deleteSaved(selected)}>
                    Delete
                  </Button>
                </Space>
              </>
            ) : (
              <>
                {inspectorPreviewUrl ? (
                  <Image
                    key={`${selected.id}-${inspVideoFrame}-${props.inspectorTimelineMs}`}
                    src={inspectorPreviewUrl}
                    alt="Current video frame"
                    style={{ borderRadius: 6, width: "100%" }}
                    preview={{ src: inspectorPreviewUrl, mask: "Zoom" }}
                  />
                ) : (
                  <TimeFacts start={selected.start} end={selected.end} />
                )}
              </>
            )}
            </div>
          </div>
        )}
      </Card>
      {selected?.kind === "ai" && !(camView && camView !== selected.side) && (
        <>
          <Card size="small" title="AI Detection Confidence" style={{ marginBottom: 12 }}>
            <FactGrid
              large
              cells={[
                [selected.tierConf ? "Spark detected" : "Confidence", `${((selected.baseConf ?? 0) * 100).toFixed(0)}%`],
                ...(selected.tierConf
                  ? ([[`${cls(selected.classId).name} class`, `${(selected.tierConf * 100).toFixed(0)}%`]] as [string, string][])
                  : []),
              ]}
            />
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                marginTop: 10,
              }}
            >
              <Button
                size="small"
                type="text"
                aria-label="Previous frame"
                icon={<StepBackwardOutlined />}
                disabled={
                  inspectorSegmentFrames.length === 0 ||
                  nearestAvailableFrameIndex(inspectorSegmentFrames, sideTime[selected.side]) <= 0
                }
                onClick={() => stepInspectorFrame(-1)}
              />
              <span style={{ fontSize: 12.5, color: token.colorTextSecondary, fontVariantNumeric: "tabular-nums" }}>
                Frame {inspVideoFrame} · {fmtTimelineMs(sideTime[selected.side])}
              </span>
              <Button
                size="small"
                type="text"
                aria-label="Next frame"
                icon={<StepForwardOutlined />}
                disabled={
                  inspectorSegmentFrames.length === 0 ||
                  nearestAvailableFrameIndex(inspectorSegmentFrames, sideTime[selected.side]) >=
                    inspectorSegmentFrames.length - 1
                }
                onClick={() => stepInspectorFrame(1)}
              />
            </div>
            <div
              style={{
                marginTop: 8,
                paddingTop: 10,
                borderTop: `1px solid ${token.colorBorderSecondary}`,
                fontSize: 13,
              }}
            >
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <span style={{ color: token.colorTextSecondary }}>AI Validation</span>
                {vlmRun && cls(selected.classId).spark ? (
                  <b style={{ color: selected.vlm === "holds" ? token.colorSuccess : token.colorError }}>
                    {selected.vlm === "holds" ? "Correct" : "Incorrect"}
                  </b>
                ) : (
                  <span style={{ color: token.colorTextQuaternary }}>Not run</span>
                )}
              </div>
              {vlmRun && cls(selected.classId).spark && (
                <div style={{ fontSize: 12.5, color: token.colorTextSecondary, marginTop: 6, lineHeight: "18px" }}>
                  {vlmEvidenceFor(selected) ||
                    modelArcText(selected.vlm === "holds" ? true : selected.vlm === "notholds" ? false : null)}
                </div>
              )}
            </div>
          </Card>
          {selected.verdict ? (
            <div
              style={{
                marginBottom: 12,
                padding: "12px 14px",
                borderRadius: 12,
                display: "flex",
                alignItems: "center",
                gap: 12,
                background: selected.verdict === "incorrect" ? token.colorErrorBg : token.colorSuccessBg,
                border: `1px solid ${selected.verdict === "incorrect" ? token.colorErrorBorder : token.colorSuccessBorder}`,
              }}
            >
              {selected.verdict === "incorrect" ? (
                <CloseCircleFilled style={{ fontSize: 22, color: token.colorError }} />
              ) : (
                <CheckCircleFilled style={{ fontSize: 22, color: token.colorSuccess }} />
              )}
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 14, fontWeight: 600, lineHeight: "20px" }}>
                  {selected.verdict === "incorrect" ? "Marked incorrect" : "Marked correct"}
                </div>
                <div style={{ fontSize: 12.5, lineHeight: "18px", color: token.colorTextSecondary }}>
                  {selected.verdict === "incorrect" ? (
                    selected.lsTaskId ? (
                      <>
                        Sent to Label Studio ·{" "}
                        {taskUrl(selected.lsTaskId) ? (
                          <a href={taskUrl(selected.lsTaskId) ?? undefined} target="_blank" rel="noreferrer">
                            #{selected.lsTaskId}
                          </a>
                        ) : (
                          `#${selected.lsTaskId}`
                        )}
                      </>
                    ) : selected.pendingSync ? (
                      "Waiting to sync to Label Studio"
                    ) : (
                      "Not sent to Label Studio"
                    )
                  ) : (
                    "Detection confirmed"
                  )}
                </div>
              </div>
              {selected.verdict === "incorrect" ? (
                <Button size="small" danger type="text" onClick={() => revertIncorrect(selected)}>
                  Revert
                </Button>
              ) : (
                <Button
                  size="small"
                  onClick={() =>
                    setDetections((prev) => prev.map((x) => (x.id === selected.id ? { ...x, verdict: null } : x)))
                  }
                >
                  Undo
                </Button>
              )}
            </div>
          ) : (
          <Card size="small" style={{ marginBottom: 12 }}>
            <div style={{ fontSize: 15, fontWeight: 600, marginBottom: 12 }}>Is this detection correct?</div>
            <style>{`
              .verdict-btn { height: 38px; min-width: 120px; border: none !important; border-radius: 10px; font-weight: 600; font-size: 14px; box-shadow: none !important; transition: background .15s; }
              .verdict-ok { background: rgba(22, 163, 74, 0.12) !important; color: #15803d !important; }
              .verdict-ok:hover:not(:disabled) { background: rgba(22, 163, 74, 0.22) !important; }
              .verdict-bad { background: rgba(220, 38, 38, 0.09) !important; color: #dc2626 !important; }
              .verdict-bad:hover:not(:disabled) { background: rgba(220, 38, 38, 0.18) !important; }
            `}</style>
            <div style={{ display: "flex", gap: 8 }}>
              <Button
                className="verdict-btn verdict-ok"
                icon={<CheckOutlined />}
                loading={saving}
                onClick={() => void setVerdict(selected, "correct")}
              >
                Correct
              </Button>
              <Button
                className="verdict-btn verdict-bad"
                icon={<CloseOutlined />}
                loading={saving}
                onClick={() => void setVerdict(selected, "incorrect")}
              >
                Incorrect
              </Button>
            </div>
            <div style={{ marginTop: 16, paddingTop: 14, borderTop: `1px solid ${token.colorBorderSecondary}` }}>
              {labelStudio.catalog ? (
                <>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      marginBottom: 6,
                      minHeight: 24,
                    }}
                  >
                    <span style={{ fontSize: 13, color: token.colorTextSecondary }}>Incorrect ones are sent to</span>
                    {labelStudio.openUrl && (
                      <Tooltip title="Open this project in Label Studio">
                        <Button
                          type="text"
                          size="small"
                          aria-label="Open this project in Label Studio"
                          icon={<ExportOutlined />}
                          href={labelStudio.openUrl}
                          target="_blank"
                          rel="noreferrer"
                        />
                      </Tooltip>
                    )}
                  </div>
                  <Select
                    style={{ width: "100%" }}
                    placeholder="Choose a project"
                    value={labelStudio.projectId ?? undefined}
                    onChange={(id) => labelStudio.setProjectId(id)}
                    options={labelStudio.catalog.projects.map((p) => ({
                      value: p.id,
                      label:
                        p.title.toLowerCase() === labelStudio.catalog!.default_project_title.toLowerCase()
                          ? `${p.title} (default)`
                          : p.title,
                    }))}
                  />
                </>
              ) : (
                <Typography.Text type="secondary">Loading Label Studio projects…</Typography.Text>
              )}
            </div>
          </Card>
          )}
        </>
      )}
      <div ref={commentsRef}>
      <Card
        size="small"
        title="Comments"
        style={{
          marginBottom: 12,
          borderColor: flashComments ? "#1677ff" : undefined,
          boxShadow: flashComments ? "0 0 0 4px rgba(22, 119, 255, 0.28)" : "0 0 0 0 rgba(22, 119, 255, 0)",
          transition: "box-shadow 0.6s ease, border-color 0.6s ease",
        }}
        styles={{
          header: {
            background: flashComments ? "rgba(22, 119, 255, 0.10)" : undefined,
            transition: "background 0.6s ease",
          },
        }}
      >
        <CommentChat
          comments={event.comments}
          me={reviewer}
          text={commentText}
          setText={setCommentText}
          onSend={() => void handleComment()}
        />
      </Card>
      </div>
    </Col>
  );
}