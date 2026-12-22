import { useState, type CSSProperties, type ReactNode } from "react";
import {
  CheckCircleFilled,
  LeftOutlined,
  PaperClipOutlined,
  PlusOutlined,
  QuestionCircleOutlined,
  RightOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import { Button, Empty, Select, Spin, Tabs, Tooltip, theme } from "antd";
import dayjs from "dayjs";
import { PageCrumbs } from "../components/PageCrumbs";
import type { EventView } from "../api";
import { AddAlarmFilesModal, missingFileCount } from "../components/AddAlarmFilesModal";
import { useCan } from "../me";
import { contextSectionTitle, formatQueueAiLabel, sparkDetectionFor, sparkTierColor } from "../constants";
import { VerificationControlTimeline } from "./verification/VerificationControlTimeline";
import { VerificationDetectionsGantt } from "./verification/VerificationDetectionsGantt";
import { VerificationFrameGallery } from "./verification/VerificationFrameGallery";
import { DetectionPanel, LabelStudioPanel, NotesPanel } from "./verification/VerificationInspectorColumn";
import { VerificationTransportBar } from "./verification/VerificationTransportBar";
import { VerificationVideoPanel } from "./verification/VerificationVideoPanel";
import { Pill, Section } from "./verification/VerificationSection";
import { useVerificationPage } from "./verification/useVerificationPage";
import { CLASSES } from "./verification/mapEventToDetections";
import { fmtTimelineMs } from "./verification/fmt";
import { LINES, OpmsDetails } from "./verification/OpmsDetails";
import { useReviewNav } from "./verification/useReviewNav";
import "./verification/verification.css";

const QUEUE_CRUMB = { name: "Alarm Queue", to: "/alarm-queue" };

const TIER_COLORS: Record<string, string> = { red: "#cf1322", orange: "#d4380d", gold: "#ad8b00" };
const TIER_COLORS_DARK: Record<string, string> = { red: "#ff4d4f", orange: "#ff7a45", gold: "#fadb14" };

export function Verification() {
  const v = useVerificationPage();
  // AI results, labels and notes are kept by demo event, so other alarms are for viewing only.
  const viewOnly = Boolean(v.dbAlarm);
  const canReview = useCan("alarms.review") && !viewOnly;
  const canRunAi = useCan("ml.run") && !viewOnly;
  const canImport = useCan("data.import");
  const [adding, setAdding] = useState(false);
  const { token } = theme.useToken();
  const nav = useReviewNav(v.event?.event_id, v.guardStaged, v.tryNext);
  const alarm = v.dbAlarm ?? nav.alarm;
  const missingFiles = v.dbAlarm ? missingFileCount(v.dbAlarm) : 0;
  const [tab, setTab] = useState("review");
  const [speed, setSpeed] = useState(1);

  const vars = {
    "--vf-primary": token.colorPrimary,
    "--vf-primary-bg": token.colorPrimaryBg,
    "--vf-text": token.colorText,
    "--vf-text-2": token.colorTextSecondary,
    "--vf-text-3": token.colorTextTertiary,
    "--vf-border": token.colorBorderSecondary,
    "--vf-split": token.colorSplit,
    "--vf-bg": token.colorBgContainer,
    "--vf-fill": token.colorFillTertiary,
    "--vf-fill-soft": token.colorFillQuaternary,
  } as CSSProperties;

  if (v.loading) {
    return (
      <PageContainer pageHeaderRender={false}>
        <PageCrumbs trail={[QUEUE_CRUMB, "Alarm"]} />
        <Centered>
          <Spin size="large" />
        </Centered>
      </PageContainer>
    );
  }

  if (!v.event) {
    return (
      <PageContainer pageHeaderRender={false}>
        <PageCrumbs trail={[QUEUE_CRUMB, "Alarm"]} />
        <Centered>
          <Empty description="No alarm selected. Open one from the Alarm Queue.">
            <Button type="primary" onClick={() => v.navigate("/alarm-queue")}>
              Go to Alarm Queue
            </Button>
          </Empty>
        </Centered>
      </PageContainer>
    );
  }

  const event = v.event;
  const spark = sparkDetectionFor(event);
  const aiLabel = formatQueueAiLabel(event);
  // Pills tint their colour, so it must be a hex colour, not the theme's rgba greys.
  const neutral = v.dark ? "#a6a6a6" : "#737373";
  const aiColor =
    spark.status === "error"
      ? token.colorError
      : spark.status === "analyzed" && spark.summary.detected
        ? ((v.dark ? TIER_COLORS_DARK : TIER_COLORS)[sparkTierColor(spark.summary.peak_tier)] ?? neutral)
        : neutral;
  const reviewed = v.aiDets.filter((d) => d.verdict).length;
  const total = v.aiDets.length;
  const line = alarm ? LINES[alarm.line_code] : undefined;

  const selection = v.selection;
  const sideTab = (
    <Tabs
      className="vf-tabs"
      activeKey={viewOnly && tab === "notes" ? "details" : tab}
      onChange={setTab}
      items={[
        {
          key: "review",
          label: "Review",
          children: viewOnly ? (
            <div className="vf-tab-body">
              <div className="vf-pick-hint">
                AI detection, labels and notes do not work on OPMS alarms yet. You can watch the footage and see
                the details.
              </div>
            </div>
          ) : (
            <div className="vf-tab-body">
              {/* Progress through the AI's detections. */}
              <div className="vf-review-row">
                <span>
                  <strong>{reviewed}</strong> of {total} checked
                </span>
                {v.eventVerified && event.reviewer ? (
                  <span className="vf-verified" style={{ color: token.colorSuccess }}>
                    <CheckCircleFilled /> {event.reviewer}
                  </span>
                ) : canReview ? (
                  <Button size="small" type="link" loading={v.saving} onClick={v.confirmSetAllCorrect} disabled={total === 0}>
                    Mark all correct
                  </Button>
                ) : null}
              </div>
              <div className="vf-progress">
                <span
                  style={{
                    width: total ? `${(reviewed / total) * 100}%` : "0%",
                    background: reviewed === total && total > 0 ? token.colorSuccess : token.colorPrimary,
                  }}
                />
              </div>
              {v.staged.length > 0 && (
                <div className="vf-section-hint" style={{ marginTop: 8, color: token.colorWarningText }}>
                  {v.staged.length} new label{v.staged.length === 1 ? "" : "s"} not saved yet.
                </div>
              )}

              <div className="vf-divider" />

              {v.selected ? (
                <DetectionPanel
                  canReview={canReview}
                  selected={v.selected}
                  saving={v.saving}
                  setSelectedId={v.setSelectedId}
                  taskUrl={v.taskUrl}
                  setStaged={v.setStaged}
                  setDetections={v.setDetections}
                  inspectorPreviewUrl={v.inspectorPreviewUrl}
                  inspectorTimelineMs={v.inspectorTimelineMs}
                  inspVideoFrame={v.inspVideoFrame}
                  inspectorSegmentFrames={v.inspectorSegmentFrames}
                  sideTime={v.sideTime}
                  stepInspectorFrame={v.stepInspectorFrame}
                  vlmRun={v.vlmRun}
                  vlmEvidenceFor={v.vlmEvidenceFor}
                  setVerdict={v.setVerdict}
                  revertIncorrect={v.revertIncorrect}
                  restageSaved={v.restageSaved}
                  deleteSaved={v.deleteSaved}
                />
              ) : (
                <div className="vf-pick-hint">
                  {total === 0
                    ? "The AI found nothing on this alarm. Run spark detection, or mark a range on the timeline to label it."
                    : "Click a detection on the timeline to check it."}
                </div>
              )}

              <div className="vf-divider" />
              <LabelStudioPanel canReview={canReview} labelStudio={v.labelStudio} lsJobs={v.lsJobs} taskUrl={v.taskUrl} />
            </div>
          ),
        },
        {
          key: "details",
          label: "Details",
          children: (
            <div className="vf-tab-body">
              {alarm && <OpmsDetails alarm={alarm} />}
              <div className="vf-kv-title">Clip</div>
              <dl className="vf-kv">
                <dt>Event ID</dt>
                <dd className="vf-mono">{event.event_id}</dd>
                <dt>Context</dt>
                <dd>{contextSectionTitle(event.context_label)}</dd>
                <dt>Date</dt>
                <dd>{event.event_date ? dayjs(event.event_date).format("D MMM YYYY") : "—"}</dd>
                <dt>Footage</dt>
                <dd>{cameraSummary(event)}</dd>
                <dt>Spark model</dt>
                <dd>{v.sparkResult?.model_version || "Not run"}</dd>
                <dt>Verdict</dt>
                <dd>
                  {event.detection_verdict === "correct"
                    ? "Detections correct"
                    : event.detection_verdict === "incorrect"
                      ? "Detections incorrect"
                      : "Not given yet"}
                </dd>
              </dl>
            </div>
          ),
        },
        {
          key: "notes",
          label: (
            <span>
              Notes{event.comments.length ? <span className="vf-count" style={{ marginLeft: 6 }}>{event.comments.length}</span> : null}
            </span>
          ),
          disabled: viewOnly,
          children: (
            <div className="vf-tab-body">
              <NotesPanel
                canReview={canReview}
                event={event}
                commentText={v.commentText}
                setCommentText={v.setCommentText}
                handleComment={v.handleComment}
              />
            </div>
          ),
        },
      ]}
    />
  );

  return (
    <PageContainer pageHeaderRender={false}>
      <div className="vf-page" style={vars}>
        <PageCrumbs
          trail={[QUEUE_CRUMB, `Alarm ${event.event_id}`]}
          leave={(to) => v.guardStaged(() => v.navigate(to))}
        />
        {/* Header: the alarm, its status, one line on what it is, and the page's actions. */}
        <div className="vf-head">
          <div style={{ minWidth: 0 }}>
            <div className="vf-title-row">
              <h1 className="vf-title">
                Alarm <span className="vf-title-id">{event.event_id}</span>
              </h1>
              {v.eventVerified ? (
                <Pill color={token.colorSuccess} dot>
                  Verified
                </Pill>
              ) : (
                <Pill color={neutral} dot>
                  Not verified
                </Pill>
              )}
              <Pill color={aiColor}>AI: {aiLabel}</Pill>
            </div>
            <div className="vf-meta">
              {alarm ? (
                <>
                  <span className="vf-line-dot" style={{ background: line?.color ?? token.colorBorder }} />
                  <span>
                    {line?.name ?? alarm.line_code.toUpperCase()} · {alarm.train_no}
                    {alarm.fault_section ? ` · ${alarm.fault_section.replace(/\s+-\s+/, " → ")}` : ""}
                    {` · ${dayjs(alarm.occurred_at).format("D MMM YYYY, HH:mm")}`}
                  </span>
                </>
              ) : (
                <span>
                  {contextSectionTitle(event.context_label)}
                  {event.event_date ? ` · ${dayjs(event.event_date).format("D MMM YYYY")}` : ""}
                </span>
              )}
            </div>
          </div>
          <div className="vf-actions">
            {canRunAi && (
              <Button size="large" icon={<ThunderboltOutlined />} loading={v.detectingSpark} onClick={() => void v.runSparkDetection()}>
                Run spark detection
              </Button>
            )}
            {v.dbAlarm && canImport && missingFiles > 0 && (
              <Button
                size="large"
                color="primary"
                variant="outlined"
                icon={<PaperClipOutlined />}
                onClick={() => setAdding(true)}
              >
                Attach Media
              </Button>
            )}
            <div className="vf-nav">
              {nav.inList && (
                <>
                  <Tooltip title={nav.prev ? `Previous alarm: ${nav.prev.source_alarm_id}` : "This is the first alarm in the list"}>
                    <Button size="large" icon={<LeftOutlined />} aria-label="Previous alarm" disabled={!nav.prev} onClick={nav.goPrev} />
                  </Tooltip>
                  <span className="vf-nav-pos" aria-live="polite">
                    {nav.position.toLocaleString()} <span>of {nav.total.toLocaleString()}</span>
                  </span>
                </>
              )}
              {(nav.inList || !viewOnly) && (
                <Tooltip title={nav.inList ? (nav.hasNext ? "Next alarm in the queue" : "This is the last alarm") : "Next unverified alarm"}>
                  <Button
                    size="large"
                    type="primary"
                    loading={v.advancing || nav.loadingMore}
                    disabled={nav.inList && !nav.hasNext}
                    onClick={() => void nav.goNext()}
                  >
                    Next alarm <RightOutlined />
                  </Button>
                </Tooltip>
              )}
            </div>
          </div>
        </div>

        <div className="vf-grid">
          <div className="vf-main">
            {/* The video stage: the cameras and their transport. */}
            <div className="vf-stage">
              <VerificationVideoPanel
                event={event}
                view={v.view}
                visibleSides={v.visibleSides}
                activeSide={v.activeSide}
                setActiveSide={v.setActiveSide}
                activeSideRef={v.activeSideRef}
                sideTime={v.sideTime}
                sidePlaying={v.sidePlaying}
                mediaErrors={v.mediaErrors}
                isSidePlayable={v.isSidePlayable}
                timelineDurationMs={v.timelineDurationMs}
                leftRef={v.leftRef}
                rightRef={v.rightRef}
                videoWrapRefs={v.videoWrapRefs}
                onVideoLoadedMetadata={v.onVideoLoadedMetadata}
                onVideoLoadedData={v.onVideoLoadedData}
                onVideoProgress={v.onVideoProgress}
                onVideoError={v.onVideoError}
                retryVideo={v.retryVideo}
                onVideoTimeUpdate={v.onVideoTimeUpdate}
                onVideoPlay={v.onVideoPlay}
                onVideoPause={v.onVideoPause}
                togglePlaySide={v.togglePlaySide}
                speed={speed}
                loop={v.loop}
              />
              <VerificationTransportBar
                anyPlaying={v.anyPlaying}
                loop={v.loop}
                setLoop={v.setLoop}
                stepBoth={v.stepBoth}
                togglePlay={v.togglePlay}
                activeSide={v.activeSide}
                sideTime={v.sideTime}
                timelineDurationMs={v.timelineDurationMs}
                view={v.view}
                setView={v.setView}
                setActiveSide={v.setActiveSide}
                speed={speed}
                setSpeed={setSpeed}
              />
            </div>

            {/* One timeline: the camera tracks, then a row per class that has detections. */}
            <Section
              title={
                <>
                  Timeline
                  <Tooltip title={TIMELINE_HELP} placement="right">
                    <QuestionCircleOutlined className="vf-help" />
                  </Tooltip>
                </>
              }
              extra={viewOnly ? undefined : (
                <div className="vf-add">
                  {selection && (
                    <span className="vf-section-hint" style={{ fontVariantNumeric: "tabular-nums" }}>
                      {fmtTimelineMs(selection.start)}–{fmtTimelineMs(selection.end)}
                    </span>
                  )}
                  <Select
                    size="small"
                    value={v.pickedClass}
                    onChange={v.setPickedClass}
                    popupMatchSelectWidth={false}
                    style={{ width: 168 }}
                    options={CLASSES.map((c) => ({
                      value: c.id,
                      label: (
                        <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                          <span className="vf-swatch" style={{ background: c.color }} />
                          {c.name}
                        </span>
                      ),
                    }))}
                  />
                  <Tooltip title={selection ? "Add the selected range as a label" : "Drag across a camera track to select a range first"}>
                    <Button size="small" type="primary" icon={<PlusOutlined />} disabled={!selection} onClick={v.stageBar}>
                      Label
                    </Button>
                  </Tooltip>
                </div>
              )}
            >
              <VerificationControlTimeline
                visibleSides={v.visibleSides}
                sidePlaying={v.sidePlaying}
                sideTime={v.sideTime}
                selection={selection}
                timelineDurationMs={v.timelineDurationMs}
                seekSide={v.seekSide}
                playSide={v.playSide}
                setSelection={v.setSelection}
              />
              <VerificationDetectionsGantt
                ganttDurMs={v.ganttDurMs}
                visibleSides={v.visibleSides}
                all={v.all}
                sideTime={v.sideTime}
                selectedId={v.selectedId}
                onSelectDet={(id) => {
                  v.selectDet(id);
                  setTab("review");
                }}
                setStaged={v.setStaged}
                setDetections={v.setDetections}
              />
            </Section>

            {v.galleryItems.length > 0 && (
              <VerificationFrameGallery
                dark={v.dark}
                visibleSides={v.visibleSides}
                items={v.galleryItems}
                onSelectAt={(id, ts) => {
                  v.selectDet(id, true, ts);
                  setTab("review");
                }}
              />
            )}
          </div>

          <aside className="vf-side">
            <section className="vf-section">{sideTab}</section>
          </aside>
        </div>
      </div>
      <AddAlarmFilesModal alarm={adding ? v.dbAlarm : null} onClose={() => setAdding(false)} onAdded={v.reload} />
    </PageContainer>
  );
}

const TIMELINE_HELP = (
  <div style={{ lineHeight: 1.7 }}>
    Click a track to jump there · drag across it to select a range · double-click to play from a point
    <br />
    Space play/pause · ← → step a frame · I / O mark the start / end of a range
  </div>
);

/** Which cameras sent footage: "Both cameras", "Left camera only", … */
function cameraSummary(event: EventView): string {
  const left = Boolean(event.left_mp4);
  const right = Boolean(event.right_mp4);
  if (left && right) return event.media_complete ? "Both cameras" : "Both cameras, incomplete";
  if (left) return "Left camera only";
  if (right) return "Right camera only";
  return "No video";
}

function Centered({ children }: { children: ReactNode }) {
  return <div style={{ display: "flex", justifyContent: "center", padding: 64 }}>{children}</div>;
}
