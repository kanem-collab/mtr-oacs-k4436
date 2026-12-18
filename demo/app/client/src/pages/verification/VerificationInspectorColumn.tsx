import {
  CheckOutlined,
  CloseOutlined,
  LinkOutlined,
  StepBackwardOutlined,
  StepForwardOutlined,
} from "@ant-design/icons";
import {
  Button,
  Card,
  Col,
  Descriptions,
  Image,
  Input,
  List,
  Select,
  Space,
  Tag,
  Typography,
} from "antd";
import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import type { EventView } from "../../api";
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
  commentText: string;
  setCommentText: (t: string) => void;
  handleComment: () => Promise<void>;
}

export function VerificationInspectorColumn(props: VerificationInspectorColumnProps) {
  const {
    event,
    selected,
    setSelectedId,
    lsJobs,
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
    commentText,
    setCommentText,
    handleComment,
  } = props;

  // Arriving from the queue's Notes icon (?focus=comments): scroll to the
  // Comments card and highlight it for a few seconds, then let it fade back.
  const { search } = useLocation();
  const commentsRef = useRef<HTMLDivElement>(null);
  const [flashComments, setFlashComments] = useState(false);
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
                <Descriptions size="small" column={3} bordered>
                  <Descriptions.Item label="start">{fmtTimelineMs(selected.start)}</Descriptions.Item>
                  <Descriptions.Item label="end">{fmtTimelineMs(selected.end)}</Descriptions.Item>
                  <Descriptions.Item label="dur">{Math.round(selected.end - selected.start)} ms</Descriptions.Item>
                </Descriptions>
                <Space wrap>
                  <Select
                    value={selected.classId}
                    onChange={(v) =>
                      setStaged((prev) => prev.map((x) => (x.id === selected.id ? { ...x, classId: v } : x)))
                    }
                    style={{ minWidth: 180 }}
                    options={CLASSES.map((c) => ({ value: c.id, label: c.name }))}
                  />
                  <Button
                    danger
                    icon={<CloseOutlined />}
                    onClick={() => {
                      setStaged((prev) => prev.filter((x) => x.id !== selected.id));
                      setSelectedId(null);
                    }}
                  >
                    Delete staged bar
                  </Button>
                </Space>
              </>
            ) : selected.kind === "human" ? (
              <>
                <Descriptions size="small" column={3} bordered>
                  <Descriptions.Item label="start">{fmtTimelineMs(selected.start)}</Descriptions.Item>
                  <Descriptions.Item label="end">{fmtTimelineMs(selected.end)}</Descriptions.Item>
                  <Descriptions.Item label="dur">{Math.round(selected.end - selected.start)} ms</Descriptions.Item>
                </Descriptions>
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
                  <Descriptions size="small" column={3} bordered>
                    <Descriptions.Item label="start">{fmtTimelineMs(selected.start)}</Descriptions.Item>
                    <Descriptions.Item label="end">{fmtTimelineMs(selected.end)}</Descriptions.Item>
                    <Descriptions.Item label="dur">{Math.round(selected.end - selected.start)} ms</Descriptions.Item>
                  </Descriptions>
                )}
              </>
            )}
          </div>
        )}
      </Card>
      {selected?.kind === "ai" && (
        <>
          <Card size="small" title="AI Detection Confidence" style={{ marginBottom: 12 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 10 }}>
              <Button
                icon={<StepBackwardOutlined />}
                disabled={
                  inspectorSegmentFrames.length === 0 ||
                  nearestAvailableFrameIndex(inspectorSegmentFrames, sideTime[selected.side]) <= 0
                }
                onClick={() => stepInspectorFrame(-1)}
              >
                Previous frame
              </Button>
              <Button
                icon={<StepForwardOutlined />}
                disabled={
                  inspectorSegmentFrames.length === 0 ||
                  nearestAvailableFrameIndex(inspectorSegmentFrames, sideTime[selected.side]) >=
                    inspectorSegmentFrames.length - 1
                }
                onClick={() => stepInspectorFrame(1)}
              >
                Next frame
              </Button>
              <Typography.Text
                type="secondary"
                style={{ fontSize: 12, fontVariantNumeric: "tabular-nums", marginLeft: "auto" }}
              >
                Frame {inspVideoFrame} · {fmtTimelineMs(sideTime[selected.side])}
              </Typography.Text>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap", fontSize: 12.5 }}>
              <span>
                {selected.tierConf ? "Spark" : "Confidence"}: <b>{((selected.baseConf ?? 0) * 100).toFixed(0)}%</b>
              </span>
              {selected.tierConf && (
                <span>
                  {cls(selected.classId).name}: <b>{(selected.tierConf * 100).toFixed(0)}%</b>
                </span>
              )}
              <span style={{ marginLeft: "auto" }}>
                Timestamp: <b>{(sideTime[selected.side] / 1000).toFixed(2)} s</b>
              </span>
            </div>
          </Card>
          <Card size="small" style={{ marginBottom: 12 }}>
            {vlmRun && cls(selected.classId).spark ? (
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <Tag color={selected.vlm === "holds" ? "success" : "error"} style={{ margin: 0 }}>
                  {selected.vlm === "holds" ? "Correct" : "Incorrect"}
                </Tag>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  AI reasoning:{" "}
                  {vlmEvidenceFor(selected) ||
                    modelArcText(selected.vlm === "holds" ? true : selected.vlm === "notholds" ? false : null)}
                </Typography.Text>
              </div>
            ) : (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                AI Validation: not run
              </Typography.Text>
            )}
          </Card>
          <Card size="small" style={{ marginBottom: 12 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <Typography.Text strong style={{ fontSize: 13, flexShrink: 0 }}>
                {selected.verdict === "correct"
                  ? `✓ Segment marked correct${selected.lsTaskId ? ` · LS #${selected.lsTaskId}` : ""}`
                  : selected.verdict === "incorrect"
                    ? `✗ Segment marked incorrect${selected.lsTaskId ? ` · LS #${selected.lsTaskId}` : ""}${selected.pendingSync ? " — ⟳ pending sync" : ""}`
                    : "Is this entire detection segment correct?"}
              </Typography.Text>
              {!selected.verdict ? (
                <div
                  style={{
                    flex: 1,
                    display: "flex",
                    justifyContent: "center",
                    minWidth: 220,
                    padding: "0 8px",
                  }}
                >
                  <div style={{ width: "100%", maxWidth: 280 }}>
                    <LabelStudioProjectSelect
                      align="center"
                      size="small"
                      value={labelStudio.projectId}
                      onChange={labelStudio.setProjectId}
                    />
                  </div>
                </div>
              ) : null}
              <div
                style={{
                  marginLeft: selected.verdict ? "auto" : undefined,
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                  flexShrink: 0,
                }}
              >
                {!selected.verdict ? (
                  <>
                    <Button
                      type="primary"
                      icon={<CheckOutlined />}
                      loading={saving}
                      onClick={() => void setVerdict(selected, "correct")}
                    >
                      Correct
                    </Button>
                    <Button
                      danger
                      icon={<CloseOutlined />}
                      loading={saving}
                      onClick={() => void setVerdict(selected, "incorrect")}
                    >
                      Incorrect
                    </Button>
                  </>
                ) : selected.verdict === "correct" ? (
                  <Button
                    onClick={() =>
                      setDetections((prev) => prev.map((x) => (x.id === selected.id ? { ...x, verdict: null } : x)))
                    }
                  >
                    Undo
                  </Button>
                ) : (
                  <>
                    {selected.lsTaskId && (
                      <Button
                        type="link"
                        icon={<LinkOutlined />}
                        href={taskUrl(selected.lsTaskId) ?? undefined}
                        target="_blank"
                        disabled={!taskUrl(selected.lsTaskId)}
                      >
                        LS #{selected.lsTaskId}
                      </Button>
                    )}
                    <Button danger type="text" onClick={() => revertIncorrect(selected)}>
                      Revert
                    </Button>
                  </>
                )}
              </div>
            </div>
          </Card>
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
        <List
          size="small"
          dataSource={event.comments}
          locale={{ emptyText: "—" }}
          renderItem={(c) => (
            <List.Item style={{ padding: "2px 0" }}>
              <Typography.Text style={{ fontSize: 12 }}>
                <strong>{c.author}</strong> — {c.text}
              </Typography.Text>
            </List.Item>
          )}
        />
        <Space.Compact style={{ width: "100%", marginTop: 8 }}>
          <Input
            size="small"
            value={commentText}
            onChange={(e) => setCommentText(e.target.value)}
            onPressEnter={() => void handleComment()}
            placeholder="Comment"
          />
          <Button size="small" onClick={() => void handleComment()}>
            Add
          </Button>
        </Space.Compact>
      </Card>
      </div>
    </Col>
  );
}