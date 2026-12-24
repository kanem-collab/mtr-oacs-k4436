import { useState, type CSSProperties, type ReactNode } from "react";
import {
  CheckCircleFilled,
  LeftOutlined,
  PaperClipOutlined,
  VideoCameraOutlined,
  PlusOutlined,
  QuestionCircleOutlined,
  RightOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import { App, Button, Empty, Grid, Select, Space, Tabs, Tooltip, theme } from "antd";
import { PageCrumbs } from "../components/PageCrumbs";
import type { ArcTime, EventView } from "../api";
import { AddAlarmFilesModal, missingFileCount } from "../components/AddAlarmFilesModal";
import { useCan } from "../me";
import { formatQueueAiLabel, sparkDetectionFor, sparkTierColor } from "../constants";
import { VerificationControlTimeline } from "./verification/VerificationControlTimeline";
import { VerificationDetectionsGantt } from "./verification/VerificationDetectionsGantt";
import { VerificationFrameGallery } from "./verification/VerificationFrameGallery";
import { DetectionPanel, LabelStudioPanel, NotesPanel } from "./verification/VerificationInspectorColumn";
import { VerificationTransportBar } from "./verification/VerificationTransportBar";
import { VerificationVideoPanel } from "./verification/VerificationVideoPanel";
import { Section } from "./verification/VerificationSection";
import { useVerificationPage } from "./verification/useVerificationPage";
import { CLASSES } from "./verification/mapEventToDetections";
import { fmtTimelineMs } from "./verification/fmt";
import { AlarmDetails } from "./verification/AlarmDetails";
import { AlarmHeading } from "./verification/AlarmHeading";
import { AlarmReviewPanel } from "./verification/AlarmReviewPanel";
import { useAlarmReview } from "./verification/useAlarmReview";
import { useReviewNav } from "./verification/useReviewNav";
import { PageLoader } from "../components/PageLoader";
import "./verification/verification.css";

const QUEUE_CRUMB = { name: "Alarm Queue", to: "/alarm-queue" };

const TIER_COLORS: Record<string, string> = { red: "#cf1322", orange: "#d4380d", gold: "#ad8b00" };
const TIER_COLORS_DARK: Record<string, string> = { red: "#ff4d4f", orange: "#ff7a45", gold: "#fadb14" };

export function Verification() {
  const v = useVerificationPage();
  // AI results and labels of single detections are kept by demo event. An alarm from the database
  // has a review of its own: a verdict on the whole alarm.
  const fromDb = Boolean(v.dbAlarm);
  const mayReview = useCan("alarms.review");
  const canReview = mayReview && !fromDb;
  const canRunAi = useCan("ml.run") && !fromDb;
  const form = useAlarmReview(v.dbAlarm);
  const { modal } = App.useApp();
  const canImport = useCan("data.import");
  const [adding, setAdding] = useState(false);
  const { token } = theme.useToken();
  /** Runs `go` (leaving this alarm), first asking to discard what is not saved. */
  const leave = (go: () => void) => {
    if (!form.dirtyRef.current) return v.guardStaged(go);
    modal.confirm({
      title: "Discard your review?",
      content: "What you entered for this alarm is not saved.",
      okText: "Discard & continue",
      cancelText: "Cancel",
      onOk: go,
    });
  };
  const nav = useReviewNav(v.event?.event_id, leave, v.tryNext);
  const alarm = v.dbAlarm ?? nav.alarm;
  const missingFiles = v.dbAlarm ? missingFileCount(v.dbAlarm) : 0;
  // An OPMS alarm whose files are not here has nothing to play.
  const noFootage = v.dbAlarm !== null && v.dbAlarm !== undefined && v.dbAlarm.media.length === 0;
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
          <PageLoader label="Loading alarm…" />
        </Centered>
      </PageContainer>
    );
  }

  if (v.loadFailed) {
    return (
      <PageContainer pageHeaderRender={false}>
        <PageCrumbs trail={[QUEUE_CRUMB, "Alarm"]} />
        <Centered>
          <Empty description="Could not load this alarm. Check your connection and try again.">
            <Space wrap style={{ justifyContent: "center" }}>
              <Button type="primary" onClick={v.reload}>
                Retry
              </Button>
              <Button onClick={() => v.navigate("/alarm-queue")}>Go to Alarm Queue</Button>
            </Space>
          </Empty>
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

  const selection = v.selection;
  // Arcs are saved in the clip's own time, which can start before the timeline does.
  const sideOf = (s: ArcTime) => (s.camera === "left" ? "L" : "R");
  const timeOf = (s: ArcTime, ms: number) => v.timelineMsFromVideo(sideOf(s), ms);
  const selected: ArcTime | null =
    selection && selection.end - selection.start >= 1
      ? {
          camera: selection.side === "L" ? "left" : "right",
          start_ms: Math.round(v.videoMsFromTimeline(selection.side, selection.start)),
          end_ms: Math.round(v.videoMsFromTimeline(selection.side, selection.end)),
        }
      : null;
  const addSelection = () => {
    if (!selected) return;
    const same = (s: ArcTime) =>
      s.camera === selected.camera && s.start_ms === selected.start_ms && s.end_ms === selected.end_ms;
    if (!form.draft.segments.some(same)) form.change({ segments: [...form.draft.segments, selected] });
    v.setSelection(null);
  };
  const saveAndNext = async () => {
    if (await form.save()) await nav.goNext();
  };
  const details = (
    <div className="vf-tab-body">
      <AlarmDetails alarm={alarm} event={event} sparkModel={v.sparkResult?.model_version} fromDb={fromDb} />
    </div>
  );
  // Without footage there is nothing to judge, only the details to show.
  const sidePanel = noFootage ? (
    details
  ) : v.dbAlarm ? (
    <Tabs
      className="vf-tabs"
      activeKey={tab === "details" ? "details" : "review"}
      onChange={setTab}
      items={[
        {
          key: "review",
          label: "Review",
          children: (
            <div className="vf-tab-body">
              <AlarmReviewPanel
                form={form}
                canReview={mayReview}
                selection={selected}
                addSelection={addSelection}
                timeOf={timeOf}
                seek={(s) => v.seekSide(sideOf(s), timeOf(s, s.start_ms))}
                saveAndNext={nav.inList && nav.hasNext ? () => void saveAndNext() : null}
              />
            </div>
          ),
        },
        { key: "details", label: "Details", children: details },
      ]}
    />
  ) : (
    <Tabs
      className="vf-tabs"
      activeKey={tab}
      onChange={setTab}
      items={[
        {
          key: "review",
          label: "Review",
          children: (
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
          children: details,
        },
        {
          key: "notes",
          label: (
            <span>
              Notes{event.comments.length ? <span className="vf-count" style={{ marginLeft: 6 }}>{event.comments.length}</span> : null}
            </span>
          ),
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
          trail={[QUEUE_CRUMB]}
          leave={(to) => leave(() => v.navigate(to))}
        />
        {/* Header: the alarm, its status, one line on what it is, and the page's actions. */}
        <div className="vf-head">
          <AlarmHeading
            event={event}
            alarm={alarm}
            verified={v.eventVerified}
            status={v.dbAlarm ? (form.review?.verification_status ?? v.dbAlarm.verification_status) : null}
            neutral={neutral}
            ai={fromDb ? null : { label: aiLabel, color: aiColor }}
          />
          <div className="vf-actions">
            {canRunAi && (
              <Button type="text" icon={<ThunderboltOutlined />} loading={v.detectingSpark} onClick={() => void v.runSparkDetection()}>
                Run spark detection
              </Button>
            )}
            {v.dbAlarm && canImport && missingFiles > 0 && !noFootage && (
              <Button
                color="primary"
                variant="outlined"
                icon={<PaperClipOutlined />}
                onClick={() => setAdding(true)}
              >
                Attach media
              </Button>
            )}
            <div className="vf-nav">
              {nav.inList && (
                <>
                  <Tooltip title={nav.prev ? `Previous alarm: ${nav.prev.source_alarm_id}` : "This is the first alarm in the list"}>
                    <Button icon={<LeftOutlined />} aria-label="Previous alarm" disabled={!nav.prev} onClick={nav.goPrev} />
                  </Tooltip>
                  <span className="vf-nav-pos" aria-live="polite">
                    {nav.position.toLocaleString()} <span>of {nav.total.toLocaleString()}</span>
                  </span>
                </>
              )}
              {(nav.inList || !fromDb) && (
                <Tooltip title={nav.inList ? (nav.hasNext ? "Next alarm in the queue" : "This is the last alarm") : "Next unverified alarm"}>
                  <Button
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
            {noFootage ? (
              <section className="vf-section vf-no-footage">
                <VideoCameraOutlined className="vf-no-footage-icon" />
                <h2>No footage yet</h2>
                <p>The videos and images of this alarm are not in OACS.</p>
                {canImport && (
                  <Button color="primary" variant="outlined" icon={<PaperClipOutlined />} onClick={() => setAdding(true)}>
                    Attach media
                  </Button>
                )}
              </section>
            ) : (
            <>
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
                onVideoEnded={(side) => {
                  if (v.loop) void v.playSide(side, 0);
                }}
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
              extra={fromDb ? undefined : (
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
                marks={form.review?.alarm_id === v.dbAlarm?.id ? form.draft.segments.map((s) => ({ side: sideOf(s), start: timeOf(s, s.start_ms), end: timeOf(s, s.end_ms) })) : []}
              />
              <VerificationDetectionsGantt
                showEmpty={!fromDb}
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
            </>
            )}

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
            <section className="vf-section">{sidePanel}</section>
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

function Centered({ children }: { children: ReactNode }) {
  // A phone has a bar above the page where a wider screen has the menu beside it.
  const phone = Grid.useBreakpoint().md === false;
  // Fills what is left of the screen beside or under the menu, so it sits in the middle at any size.
  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        minHeight: `calc(100dvh - ${phone ? 220 : 160}px)`,
        padding: 16,
        textAlign: "center",
      }}
    >
      {children}
    </div>
  );
}
