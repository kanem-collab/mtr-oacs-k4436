import {
  ArrowLeftOutlined,
  DeleteOutlined,
  ExperimentOutlined,
  PauseCircleFilled,
  PlayCircleFilled,
  RetweetOutlined,
  SaveOutlined,
  StepForwardOutlined,
  ThunderboltFilled,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import {
  Alert,
  App,
  Badge,
  Button,
  Card,
  Col,
  Descriptions,
  Divider,
  Empty,
  Input,
  List,
  Radio,
  Row,
  Segmented,
  Space,
  Spin,
  Statistic,
  Tag,
  Tooltip,
  Typography,
} from "antd";
import { useCallbackRef } from "./useCallbackRef";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  addComment,
  fetchEvent,
  fetchEvents,
  fetchNextUnverified,
  mediaUrl,
  runEventVlm,
  saveLabel,
  saveSegments,
  type ArcSegment,
  type EventView,
} from "../api";
import { ArcTimeline } from "../components/ArcTimeline";
import {
  HUMAN_LABELS,
  contextColor,
  contextSectionDescription,
  contextSectionTitle,
  contextOpmsFolder,
  fmtMs,
  humanLabelColor,
  modelArcText,
  modelLabelColor,
} from "../constants";
import { useReviewer, useThemeMode } from "../main";

function brightnessEnvelope(seed: string): number[] {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  const out: number[] = [];
  let x = (h >>> 0) / 0xffffffff;
  for (let i = 0; i < 64; i++) {
    x = (x * 9301 + 49297) % 233280 / 233280;
    const base = 0.25 + 0.2 * Math.sin(i / 5);
    out.push(Math.max(0.05, Math.min(1, base + x * 0.35)));
  }
  return out;
}

export function Verification() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { message } = App.useApp();
  const { dark } = useThemeMode();
  const { reviewer } = useReviewer();

  const [event, setEvent] = useState<EventView | null>(null);
  const [loading, setLoading] = useState(true);
  const [segments, setSegments] = useState<ArcSegment[]>([]);
  const [humanLabel, setHumanLabel] = useState<string | null>(null);
  const [activeSegId, setActiveSegId] = useState<string | null>(null);
  const [currentMs, setCurrentMs] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [loop, setLoop] = useState(false);
  const [saving, setSaving] = useState(false);
  const [advancing, setAdvancing] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [commentText, setCommentText] = useState("");
  const [durationMs, setDurationMs] = useState(5000);
  const [leftDurationMs, setLeftDurationMs] = useState(0);
  const [rightDurationMs, setRightDurationMs] = useState(0);
  const [inMark, setInMark] = useState<number | null>(null);
  const [dirty, setDirty] = useState(false);

  const leftRef = useRef<HTMLVideoElement>(null);
  const rightRef = useRef<HTMLVideoElement>(null);
  const rafRef = useRef<number>(0);
  const leftDur = useRef(0);
  const rightDur = useRef(0);

  const leftPlayable = !!event && event.assets.left_mp4.exists && !event.assets.left_mp4.is_zero_byte;
  const rightPlayable = !!event && event.assets.right_mp4.exists && !event.assets.right_mp4.is_zero_byte;

  /** Which side has the longer clip — it drives the playhead once lengths diverge. */
  const longerSide = (): "left" | "right" | null => {
    if (!leftPlayable && !rightPlayable) return null;
    if (!leftPlayable) return "right";
    if (!rightPlayable) return "left";
    return leftDur.current >= rightDur.current ? "left" : "right";
  };

  const master = () => {
    const side = longerSide();
    if (side === "left") return leftRef.current;
    if (side === "right") return rightRef.current;
    return null;
  };

  const shorterVideo = () => {
    const longer = longerSide();
    if (!longer) return null;
    const shorterSide = longer === "left" ? "right" : "left";
    if (shorterSide === "left" && !leftPlayable) return null;
    if (shorterSide === "right" && !rightPlayable) return null;
    return shorterSide === "left" ? leftRef.current : rightRef.current;
  };

  const sideDurMs = (side: "left" | "right") =>
    side === "left" ? leftDur.current : rightDur.current;

  // ---- load event ----
  const loadEvent = useCallback(
    (eventId: string) => {
      setLoading(true);
      fetchEvent(eventId)
        .then((ev) => {
          setEvent(ev);
          setSegments(ev.arc_segments.map((s) => ({ ...s })));
          setHumanLabel(ev.human_label);
          setActiveSegId(null);
          setCurrentMs(0);
          setDirty(false);
          leftDur.current = 0;
          rightDur.current = 0;
          setLeftDurationMs(0);
          setRightDurationMs(0);
          setPlaying(false);
        })
        .catch(() => message.error("Failed to load event"))
        .finally(() => setLoading(false));
    },
    [message],
  );

  useEffect(() => {
    if (id) {
      loadEvent(id);
    } else {
      // no id: jump to first unverified complete event
      fetchEvents({ status: "unverified", completeness: "complete", pageSize: 1 }).then((res) => {
        if (res.items[0]) navigate(`/verify/${res.items[0].event_id}`, { replace: true });
        else setLoading(false);
      });
    }
  }, [id, loadEvent, navigate]);

  const brightness = useMemo(
    () => (event ? brightnessEnvelope(event.event_id) : []),
    [event],
  );

  const clipEndMarkers = useMemo(() => {
    if (!leftPlayable || !rightPlayable || !leftDurationMs || !rightDurationMs) return [];
    if (Math.abs(leftDurationMs - rightDurationMs) < 50) return [];
    const markers: Array<{ label: string; ms: number; color: string }> = [];
    if (leftDurationMs < rightDurationMs) {
      markers.push({ label: "Left", ms: leftDurationMs, color: "#13c2c2" });
    }
    if (rightDurationMs < leftDurationMs) {
      markers.push({ label: "Right", ms: rightDurationMs, color: "#722ed1" });
    }
    return markers;
  }, [leftPlayable, rightPlayable, leftDurationMs, rightDurationMs]);

  // ---- playback sync loop ----
  const tick = useCallback(() => {
    const m = master();
    if (m) {
      const longer = longerSide();
      const masterDur = longer ? sideDurMs(longer) : durationMs;
      let cur = m.currentTime * 1000;

      // Longer clip finished — stop everything.
      if (m.ended || (masterDur > 0 && cur >= masterDur - 40)) {
        leftRef.current?.pause();
        rightRef.current?.pause();
        setPlaying(false);
        cur = Math.min(cur, masterDur || cur);
        setCurrentMs(cur);
        rafRef.current = requestAnimationFrame(tick);
        return;
      }

      setCurrentMs(cur);

      const shorter = shorterVideo();
      if (shorter && longer) {
        const shorterSide = longer === "left" ? "right" : "left";
        const shortDur = sideDurMs(shorterSide);
        if (cur <= shortDur) {
          if (Math.abs(shorter.currentTime - m.currentTime) > 0.12) {
            try {
              shorter.currentTime = m.currentTime;
            } catch {
              /* ignore */
            }
          }
        } else {
          // Shorter clip ended — hold last frame while longer keeps going.
          const endT = shortDur / 1000 - 0.001;
          if (shorter.currentTime < endT - 0.05) {
            try {
              shorter.currentTime = endT;
            } catch {
              /* ignore */
            }
          }
          shorter.pause();
        }
      }

      if (loop && activeSegId) {
        const seg = segments.find((x) => x.segment_id === activeSegId);
        if (seg && cur >= seg.end_ms) {
          seekTo(seg.start_ms);
        }
      }
    }
    rafRef.current = requestAnimationFrame(tick);
  }, [loop, activeSegId, segments, leftPlayable, rightPlayable, durationMs]);

  useEffect(() => {
    rafRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafRef.current);
  }, [tick]);

  const seekTo = useCallbackRef((ms: number) => {
    const clamped = Math.max(0, Math.min(durationMs, ms));
    const t = clamped / 1000;
    if (leftRef.current && leftPlayable && leftDur.current > 0) {
      try {
        leftRef.current.currentTime = Math.min(t, leftDur.current / 1000 - 0.001);
      } catch {}
    }
    if (rightRef.current && rightPlayable && rightDur.current > 0) {
      try {
        rightRef.current.currentTime = Math.min(t, rightDur.current / 1000 - 0.001);
      } catch {}
    }
    setCurrentMs(clamped);
  });

  const togglePlay = useCallback(() => {
    const m = master();
    const shorter = shorterVideo();
    if (!m) return;
    if (m.paused) {
      const longer = longerSide();
      const masterDur = longer ? sideDurMs(longer) : durationMs;
      if (m.ended || m.currentTime * 1000 >= masterDur - 40) {
        seekTo(0);
      }
      m.play();
      if (shorter && longer) {
        const shorterSide = longer === "left" ? "right" : "left";
        if (m.currentTime * 1000 < sideDurMs(shorterSide)) {
          shorter.play();
        }
      }
      setPlaying(true);
    } else {
      leftRef.current?.pause();
      rightRef.current?.pause();
      setPlaying(false);
    }
  }, [leftPlayable, rightPlayable, durationMs]);

  const pausePlayback = useCallbackRef(() => {
    leftRef.current?.pause();
    rightRef.current?.pause();
    setPlaying(false);
  });

  // ---- keyboard shortcuts ----
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (e.code === "Space") {
        e.preventDefault();
        togglePlay();
      } else if (e.key === "i" || e.key === "[") {
        setInMark(currentMs);
        message.info(`Mark in @ ${fmtMs(currentMs)}`);
      } else if (e.key === "o" || e.key === "]") {
        commitOut(currentMs);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  });

  const commitOut = (outMs: number) => {
    const start = inMark ?? Math.max(0, outMs - 500);
    const lo = Math.min(start, outMs);
    const hi = Math.max(start, outMs);
    if (hi - lo < 60) {
      message.warning("Segment too short");
      return;
    }
    addSegment(lo, hi);
    setInMark(null);
  };

  const nextSegId = () => {
    let n = 1;
    const ids = new Set(segments.map((s) => s.segment_id));
    while (ids.has(`seg-${n}`)) n++;
    return `seg-${n}`;
  };

  const addSegment = (start: number, end: number) => {
    if (!event) return;
    const id = nextSegId();
    const seg: ArcSegment = {
      event_id: event.event_id,
      segment_id: id,
      view: "both",
      start_ms: Math.round(start),
      end_ms: Math.round(end),
      duration_ms: Math.round(end - start),
      reviewer: reviewer || null,
      reviewed_at: new Date().toISOString(),
    };
    setSegments((s) => [...s, seg]);
    setActiveSegId(id);
    setDirty(true);
  };

  const updateSegments = (next: ArcSegment[]) => {
    setSegments(next);
    setDirty(true);
  };

  const deleteSegment = (segId: string) => {
    setSegments((s) => s.filter((x) => x.segment_id !== segId));
    if (activeSegId === segId) setActiveSegId(null);
    setDirty(true);
  };

  const setSegView = (segId: string, view: ArcSegment["view"]) => {
    setSegments((s) =>
      s.map((x) => (x.segment_id === segId ? { ...x, view } : x)),
    );
    setDirty(true);
  };

  const jumpToSegment = (seg: ArcSegment) => {
    setActiveSegId(seg.segment_id);
    seekTo(seg.start_ms);
  };

  // ---- navigation: jump to the next unverified event for fast review ----
  const goNext = useCallback(async () => {
    if (!event) return;
    setAdvancing(true);
    try {
      const nextId = await fetchNextUnverified({
        event_id: event.event_id,
        sort_key: event.sort_key,
      });
      if (nextId) {
        navigate(`/verify/${nextId}`);
      } else {
        message.success("No more unverified events 🎉");
        navigate("/queue");
      }
    } catch {
      message.error("Could not load next event");
    } finally {
      setAdvancing(false);
    }
  }, [event, navigate, message]);

  // ---- save ----
  const handleSave = async (advance = false) => {
    if (!event) return;
    if (!humanLabel) {
      message.warning("Select a clip-level label before saving.");
      return;
    }
    if (!reviewer) {
      message.warning("Set your reviewer name (top-right) before saving.");
      return;
    }
    setSaving(true);
    try {
      await saveSegments(event.event_id, segments, reviewer);
      const updated = await saveLabel(event.event_id, humanLabel, reviewer);
      setEvent(updated);
      setSegments(updated.arc_segments.map((s) => ({ ...s })));
      setDirty(false);
      message.success("Verification saved");
      if (advance) await goNext();
    } catch (e) {
      message.error("Save failed");
    } finally {
      setSaving(false);
    }
  };

  const handleRunVlm = async () => {
    if (!event) return;
    setAnalyzing(true);
    message.loading({ content: "Running VLM…", key: "vlm", duration: 0 });
    try {
      const updated = await runEventVlm(event.event_id);
      setEvent(updated);
      message.success({
        content: `VLM: arc ${updated.model_prediction.arc ? "detected" : "not detected"}`,
        key: "vlm",
      });
    } catch (e) {
      message.error({ content: `VLM failed: ${(e as Error).message}`, key: "vlm" });
    } finally {
      setAnalyzing(false);
    }
  };

  const handleComment = async () => {
    if (!event || !commentText.trim()) return;
    const updated = await addComment(
      event.event_id,
      commentText.trim(),
      reviewer || "anonymous",
    );
    setEvent(updated);
    setCommentText("");
    message.success("Comment added");
  };

  const onLoadedMeta = (which: "left" | "right") => () => {
    const el = which === "left" ? leftRef.current : rightRef.current;
    if (!el) return;
    const ms = el.duration * 1000;
    if (which === "left") {
      leftDur.current = ms;
      setLeftDurationMs(ms);
    } else {
      rightDur.current = ms;
      setRightDurationMs(ms);
    }
    const d = Math.max(leftDur.current, rightDur.current);
    if (d && isFinite(d)) setDurationMs(d);
  };

  const sideFinished = (side: "left" | "right") => {
    const d = side === "left" ? leftDurationMs : rightDurationMs;
    return d > 0 && d < durationMs && currentMs >= d - 30;
  };

  const arcDuration = segments.reduce((sum, s) => sum + Math.max(0, s.duration_ms), 0);
  const labelEncouragesSegments = humanLabel === "True Arc";

  if (loading) {
    return (
      <PageContainer header={{ title: "Verification" }}>
        <div style={{ textAlign: "center", padding: 80 }}>
          <Spin size="large" />
        </div>
      </PageContainer>
    );
  }

  if (!event) {
    return (
      <PageContainer header={{ title: "Verification" }}>
        <Empty description="No event selected. Open one from the Alarm Queue." />
        <div style={{ textAlign: "center" }}>
          <Button type="primary" onClick={() => navigate("/queue")}>
            Go to Alarm Queue
          </Button>
        </div>
      </PageContainer>
    );
  }

  const videoPanel = (side: "left" | "right") => {
    const playable = side === "left" ? leftPlayable : rightPlayable;
    const url = mediaUrl(side === "left" ? event.left_mp4 : event.right_mp4);
    const ref = side === "left" ? leftRef : rightRef;
    const sideDur = side === "left" ? leftDurationMs : rightDurationMs;
    const finished = sideFinished(side);
    return (
      <div className="video-frame" style={{ aspectRatio: "16 / 9", background: "#000" }}>
        <span className="video-badge">
          {side === "left" ? "LEFT" : "RIGHT"}
          {sideDur > 0 ? ` · ${fmtMs(sideDur)}` : ""}
        </span>
        {playable ? (
          <>
            <video
              ref={ref}
              src={url}
              preload="auto"
              playsInline
              muted
              onLoadedMetadata={onLoadedMeta(side)}
              onClick={togglePlay}
              style={{ width: "100%", height: "100%", objectFit: "contain" }}
            />
            {finished && (
              <div className="video-ended-overlay">
                <Tag color="default" style={{ margin: 0 }}>
                  Clip ended
                </Tag>
              </div>
            )}
          </>
        ) : (
          <div
            style={{
              height: "100%",
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              color: "#fff",
              gap: 8,
            }}
          >
            <Tag color="error">Media unavailable</Tag>
            <Typography.Text style={{ color: "#bbb", fontSize: 12 }}>
              Zero-byte or missing {side} clip
            </Typography.Text>
          </div>
        )}
      </div>
    );
  };

  return (
    <PageContainer
      header={{
        title: (
          <Space>
            <Button
              type="text"
              icon={<ArrowLeftOutlined />}
              onClick={() => navigate("/queue")}
            />
            <span>Event {event.event_id}</span>
            <Tag color={contextColor(event.context_label)}>
              {contextSectionTitle(event.context_label)}
            </Tag>
            {event.verification_status === "verified" ? (
              <Badge
                status="success"
                text={event.reviewer ? `Verified by ${event.reviewer}` : "Verified"}
              />
            ) : (
              <Badge status="default" text="Unverified" />
            )}
          </Space>
        ),
        breadcrumb: {
          items: [{ title: "OACS" }, { title: "Verification" }, { title: event.event_id }],
        },
        extra: [
          <Button
            key="next"
            icon={<StepForwardOutlined />}
            loading={advancing}
            onClick={goNext}
          >
            Next unverified
          </Button>,
        ],
      }}
    >
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={16}>
          <Card size="small" styles={{ body: { padding: 12 } }}>
            <Row gutter={[12, 12]}>
              <Col span={12}>{videoPanel("left")}</Col>
              <Col span={12}>{videoPanel("right")}</Col>
            </Row>

            {/* transport */}
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 12,
                margin: "12px 0 6px",
              }}
            >
              <Button
                type="primary"
                shape="circle"
                size="large"
                icon={playing ? <PauseCircleFilled /> : <PlayCircleFilled />}
                onClick={togglePlay}
              />
              <Typography.Text strong style={{ fontVariantNumeric: "tabular-nums" }}>
                {fmtMs(currentMs)} / {fmtMs(durationMs)}
              </Typography.Text>
              {leftPlayable && rightPlayable && leftDurationMs > 0 && rightDurationMs > 0 && (
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  Left {fmtMs(leftDurationMs)} · Right {fmtMs(rightDurationMs)}
                </Typography.Text>
              )}
              <Divider type="vertical" />
              <Space size={4}>
                <Tooltip title="Mark in (i / [)">
                  <Button size="small" onClick={() => setInMark(currentMs)}>
                    Mark in
                  </Button>
                </Tooltip>
                <Tooltip title="Mark out (o / ])">
                  <Button size="small" onClick={() => commitOut(currentMs)}>
                    Mark out
                  </Button>
                </Tooltip>
                {inMark !== null && <Tag color="blue">in @ {fmtMs(inMark)}</Tag>}
              </Space>
              <Divider type="vertical" />
              <Tooltip title="Loop the selected arc segment">
                <Button
                  size="small"
                  type={loop ? "primary" : "default"}
                  icon={<RetweetOutlined />}
                  onClick={() => setLoop((l) => !l)}
                >
                  Loop
                </Button>
              </Tooltip>
            </div>

            <ArcTimeline
              durationMs={durationMs}
              currentMs={currentMs}
              segments={segments}
              activeSegmentId={activeSegId}
              brightness={brightness}
              dark={dark}
              clipEndMarkers={clipEndMarkers}
              onSeek={seekTo}
              onChange={updateSegments}
              onSelectSegment={setActiveSegId}
              onScrubStart={pausePlayback}
            />

            <Alert
              style={{ marginTop: 18 }}
              type="info"
              showIcon
              message="Drag the red marker to scrub through the clip. Drag on the timeline to mark an arc range, and drag handles to fine-tune. Click a segment then enable Loop to replay it. The faint blue line is a heuristic brightness envelope, not ground truth."
            />

            {/* JPG key-frame quick reference */}
            <Divider orientation="left" plain style={{ marginTop: 16 }}>
              Key-frame thumbnails
            </Divider>
            <Row gutter={12}>
              {(["left", "right"] as const).map((side) => {
                const jpg = side === "left" ? event.left_jpg : event.right_jpg;
                const asset = side === "left" ? event.assets.left_jpg : event.assets.right_jpg;
                return (
                  <Col span={12} key={side}>
                    {asset.exists && !asset.is_zero_byte ? (
                      <img
                        src={mediaUrl(jpg)}
                        alt={`${side} key frame`}
                        style={{ width: "100%", borderRadius: 8, display: "block" }}
                      />
                    ) : (
                      <div
                        style={{
                          aspectRatio: "16/9",
                          background: dark ? "#1f1f1f" : "#f5f5f5",
                          borderRadius: 8,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                        }}
                      >
                        <Tag>No {side} key frame</Tag>
                      </div>
                    )}
                  </Col>
                );
              })}
            </Row>
          </Card>
        </Col>

        {/* sidebar */}
        <Col xs={24} lg={8}>
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            {/* model prediction (clearly separated) */}
            <Card
              size="small"
              title={
                <Space>
                  <ThunderboltFilled style={{ color: "#fa8c16" }} />
                  VLM arc prediction
                </Space>
              }
              extra={
                event.model_prediction.arc !== null && (
                  <Button
                    size="small"
                    type="text"
                    icon={<ExperimentOutlined />}
                    loading={analyzing}
                    onClick={handleRunVlm}
                  >
                    Re-run
                  </Button>
                )
              }
            >
              {event.model_prediction.arc === null ? (
                <Space direction="vertical" style={{ width: "100%" }}>
                  <Typography.Text type="secondary">
                    Not analyzed yet. Run the MiniCPM-V arc detector on this clip — the
                    model stays loaded so later runs are fast.
                  </Typography.Text>
                  <Button
                    type="primary"
                    icon={<ExperimentOutlined />}
                    loading={analyzing}
                    onClick={handleRunVlm}
                    block
                  >
                    Analyze this clip with VLM
                  </Button>
                </Space>
              ) : (
                <Space direction="vertical" style={{ width: "100%" }}>
                  <Space wrap align="center">
                    <Typography.Text type="secondary">Arc detected:</Typography.Text>
                    <Tag
                      color={modelLabelColor(event.model_prediction.label)}
                      style={{ fontSize: 14, padding: "2px 10px" }}
                    >
                      {modelArcText(event.model_prediction.arc)}
                    </Tag>
                    <Statistic
                      valueStyle={{ fontSize: 16 }}
                      value={event.model_prediction.confidence * 100}
                      precision={0}
                      suffix="% conf."
                    />
                  </Space>
                  {event.model_prediction.when && (
                    <Typography.Text style={{ fontSize: 12 }}>
                      <strong>When:</strong> {event.model_prediction.when}
                    </Typography.Text>
                  )}
                  {event.model_prediction.evidence && (
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      {event.model_prediction.evidence}
                    </Typography.Text>
                  )}
                  <Typography.Text type="secondary" style={{ fontSize: 11 }}>
                    {event.model_prediction.model_version} · decision-support only, not
                    confirmed truth.
                  </Typography.Text>
                </Space>
              )}
            </Card>

            {/* human verification */}
            <Card size="small" title="Human verification">
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                Is this a real arc? (required)
              </Typography.Text>
              <Radio.Group
                style={{ display: "block", marginTop: 8 }}
                value={humanLabel}
                onChange={(e) => {
                  setHumanLabel(e.target.value);
                  setDirty(true);
                }}
              >
                <Space direction="vertical">
                  {HUMAN_LABELS.map((l) => (
                    <Radio key={l} value={l}>
                      <Tag color={humanLabelColor(l)}>{l}</Tag>
                    </Radio>
                  ))}
                </Space>
              </Radio.Group>

              {labelEncouragesSegments && segments.length === 0 && (
                <Alert
                  style={{ marginTop: 12 }}
                  type="warning"
                  showIcon
                  message="Mark at least one arc segment for a True Arc label."
                />
              )}

              <Button
                type="primary"
                icon={<StepForwardOutlined />}
                block
                style={{ marginTop: 16 }}
                loading={saving}
                onClick={() => handleSave(true)}
                disabled={!humanLabel}
              >
                Save & next {dirty ? "•" : ""}
              </Button>
              <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                <Button
                  icon={<SaveOutlined />}
                  loading={saving}
                  onClick={() => handleSave(false)}
                  disabled={!humanLabel}
                  style={{ flex: 1 }}
                >
                  Save
                </Button>
                <Tooltip title="Go to next unverified event without saving">
                  <Button
                    icon={<StepForwardOutlined />}
                    loading={advancing}
                    onClick={goNext}
                    style={{ flex: 1 }}
                  >
                    Skip
                  </Button>
                </Tooltip>
              </div>
            </Card>

            {/* segments list */}
            <Card
              size="small"
              title={`Arc segments (${segments.length})`}
              extra={
                <Typography.Text type="secondary">
                  Total {fmtMs(arcDuration)}
                </Typography.Text>
              }
            >
              {segments.length === 0 ? (
                <Empty
                  image={Empty.PRESENTED_IMAGE_SIMPLE}
                  description="No arc segments. Drag on the timeline or use Mark in/out."
                />
              ) : (
                <List
                  size="small"
                  dataSource={segments.filter((s) => s.duration_ms >= 60)}
                  renderItem={(s) => (
                    <List.Item
                      style={{
                        cursor: "pointer",
                        background:
                          s.segment_id === activeSegId
                            ? dark
                              ? "#111d2c"
                              : "#e6f4ff"
                            : undefined,
                        borderRadius: 6,
                        padding: 8,
                      }}
                      onClick={() => jumpToSegment(s)}
                      actions={[
                        <Button
                          key="del"
                          type="text"
                          danger
                          size="small"
                          icon={<DeleteOutlined />}
                          onClick={(e) => {
                            e.stopPropagation();
                            deleteSegment(s.segment_id);
                          }}
                        />,
                      ]}
                    >
                      <Space direction="vertical" size={2}>
                        <Typography.Text strong>
                          {fmtMs(s.start_ms)} → {fmtMs(s.end_ms)}{" "}
                          <Typography.Text type="secondary">
                            ({s.duration_ms} ms)
                          </Typography.Text>
                        </Typography.Text>
                        <Segmented
                          size="small"
                          value={s.view}
                          onChange={(v) => setSegView(s.segment_id, v as ArcSegment["view"])}
                          options={[
                            { label: "Both", value: "both" },
                            { label: "Left", value: "left" },
                            { label: "Right", value: "right" },
                          ]}
                        />
                      </Space>
                    </List.Item>
                  )}
                />
              )}
            </Card>

            {/* metadata */}
            <Card size="small" title="Event metadata & context">
              <div style={{ marginBottom: 12 }}>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  Track section
                </Typography.Text>
                <div style={{ marginTop: 6 }}>
                  <Tag
                    color={contextColor(event.context_label)}
                    style={{ fontSize: 13, padding: "2px 10px", marginInlineEnd: 0 }}
                  >
                    {contextSectionTitle(event.context_label)}
                  </Tag>
                </div>
                {contextSectionDescription(event.context_label) && (
                  <Typography.Paragraph
                    type="secondary"
                    style={{ fontSize: 12, margin: "8px 0 0" }}
                  >
                    {contextSectionDescription(event.context_label)}
                  </Typography.Paragraph>
                )}
              </div>
              <Descriptions column={1} size="small">
                <Descriptions.Item label="Event ID">{event.event_id}</Descriptions.Item>
                <Descriptions.Item label="Date">
                  {event.event_date ?? "—"}
                </Descriptions.Item>
                <Descriptions.Item label="OPMS folder">
                  {contextOpmsFolder(event.context_label)}
                </Descriptions.Item>
                {event.line && (
                  <Descriptions.Item label="Line">{event.line}</Descriptions.Item>
                )}
                {event.environment && (
                  <Descriptions.Item label="Environment">
                    {event.environment}
                  </Descriptions.Item>
                )}
                <Descriptions.Item label="Source group">
                  {event.source_group}
                </Descriptions.Item>
                <Descriptions.Item label="Source path">
                  <Typography.Text style={{ fontSize: 12 }} copyable>
                    {event.source_path}
                  </Typography.Text>
                </Descriptions.Item>
                <Descriptions.Item label="Overlay arc duration">
                  {event.metadata.overlay_arc_duration_ms
                    ? `${event.metadata.overlay_arc_duration_ms} ms`
                    : "— (OCR pending)"}
                </Descriptions.Item>
              </Descriptions>
            </Card>

            {/* comments */}
            <Card size="small" title={`Comments (${event.comments.length})`}>
              {event.comments.length > 0 && (
                <List
                  size="small"
                  dataSource={event.comments}
                  style={{ marginBottom: 8 }}
                  renderItem={(c) => (
                    <List.Item>
                      <Space direction="vertical" size={0}>
                        <Typography.Text strong style={{ fontSize: 12 }}>
                          {c.author}{" "}
                          <Typography.Text type="secondary" style={{ fontWeight: 400 }}>
                            {new Date(c.created_at).toLocaleString()}
                          </Typography.Text>
                        </Typography.Text>
                        <Typography.Text>{c.text}</Typography.Text>
                      </Space>
                    </List.Item>
                  )}
                />
              )}
              <Space.Compact style={{ width: "100%" }}>
                <Input
                  placeholder="Add a review comment"
                  value={commentText}
                  onChange={(e) => setCommentText(e.target.value)}
                  onPressEnter={handleComment}
                />
                <Button onClick={handleComment}>Add</Button>
              </Space.Compact>
            </Card>
          </Space>
        </Col>
      </Row>
    </PageContainer>
  );
}
