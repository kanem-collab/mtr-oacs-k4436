import type { ReactNode } from "react";
import { ArrowLeftOutlined, ArrowRightOutlined, DownOutlined, InfoCircleOutlined, ThunderboltFilled } from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import { Breadcrumb, Button, Col, Dropdown, Empty, Row, Spin, Tag, Tooltip } from "antd";
import dayjs from "dayjs";
import { formatQueueAiLabel } from "../constants";
import { VerificationControlTimeline } from "./verification/VerificationControlTimeline";
import { VerificationDetectionsGantt } from "./verification/VerificationDetectionsGantt";
import { VerificationFrameGallery } from "./verification/VerificationFrameGallery";
import { VerificationInspectorColumn } from "./verification/VerificationInspectorColumn";
import { VerificationModals } from "./verification/VerificationModals";
import { VerificationTransportBar } from "./verification/VerificationTransportBar";
import { VerificationVideoPanel } from "./verification/VerificationVideoPanel";
import { useVerificationPage } from "./verification/useVerificationPage";

export function Verification() {
  const v = useVerificationPage();

  if (v.loading) {
    return (
      <PageContainer header={{ title: "Verification" }}>
        <Centered>
          <Spin size="large" />
        </Centered>
      </PageContainer>
    );
  }

  if (!v.event) {
    return (
      <PageContainer header={{ title: "Verification" }}>
        <Empty description="No event selected. Open one from the Alarm Queue." />
        <div style={{ textAlign: "center" }}>
          <Button type="primary" onClick={() => v.navigate("/queue")}>
            Go to Alarm Queue
          </Button>
        </div>
      </PageContainer>
    );
  }

  const event = v.event;

  return (
    <PageContainer pageHeaderRender={() => null}>
      <Breadcrumb
        style={{ margin: "16px 0 12px" }}
        items={[
          { title: "OACS" },
          {
            title: (
              <a
                href="/queue"
                onClick={(e) => {
                  e.preventDefault();
                  v.navigate("/queue");
                }}
              >
                Alarm Queue
              </a>
            ),
          },
          { title: "Verification" },
          { title: event.event_id },
        ]}
      />
      <div style={{ marginBottom: 16 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: 22, fontWeight: 600, lineHeight: "28px" }}>Event {event.event_id}</div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 4, flexWrap: "wrap" }}>
              <Tag color="orange" style={{ margin: 0 }}>
                {formatQueueAiLabel(event)}
              </Tag>
              <Tag color={v.eventVerified ? "success" : "error"} style={{ margin: 0 }}>
                {v.eventVerified ? "● Verified" : "● Not verified"}
              </Tag>
              {event.event_date && (
                <span style={{ fontSize: 13, color: "#8c8c8c" }}>{dayjs(event.event_date).format("D MMM YYYY")}</span>
              )}
            </div>
          </div>
          <div style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <Tooltip title="Clip info">
              <Button aria-label="Clip info" icon={<InfoCircleOutlined />} onClick={() => v.setClipOpen(true)} />
            </Tooltip>
            <Button loading={v.saving} onClick={v.confirmSetAllCorrect}>
              Validate everything
            </Button>
            <Dropdown
              trigger={["click"]}
              menu={{
                items: [
                  { key: "vlm", label: "AI Validation", disabled: v.analyzing },
                  { key: "spark", label: "Run spark detection", disabled: v.detectingSpark },
                ],
                onClick: ({ key }) => {
                  if (key === "vlm") void v.runVlm();
                  if (key === "spark") void v.runSparkDetection();
                },
              }}
            >
              <Button icon={<ThunderboltFilled />} loading={v.analyzing || v.detectingSpark}>
                AI tools <DownOutlined style={{ fontSize: 11 }} />
              </Button>
            </Dropdown>
            <Button icon={<ArrowLeftOutlined />} disabled={!v.hasPrevious} onClick={v.tryPrevious}>
              Previous
            </Button>
            <Button
              type="primary"
              iconPosition="end"
              icon={<ArrowRightOutlined />}
              disabled={!v.hasNext}
              onClick={v.tryNext}
            >
              Next
            </Button>
          </div>
        </div>
      </div>
      <Row gutter={[12, 12]}>
        <Col xs={24} lg={16}>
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
            onVideoTimeUpdate={v.onVideoTimeUpdate}
            onVideoPlay={v.onVideoPlay}
            onVideoPause={v.onVideoPause}
            togglePlaySide={v.togglePlaySide}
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
          />
          <VerificationControlTimeline
            dark={v.dark}
            ganttDurMs={v.ganttDurMs}
            visibleSides={v.visibleSides}
            sidePlaying={v.sidePlaying}
            sideTime={v.sideTime}
            selection={v.selection}
            pickedClass={v.pickedClass}
            setPickedClass={v.setPickedClass}
            onStageBar={v.stageBar}
            timelineDurationMs={v.timelineDurationMs}
            seekSide={v.seekSide}
            playSide={v.playSide}
            togglePlaySide={v.togglePlaySide}
            setSelection={v.setSelection}
          />
          <VerificationDetectionsGantt
            dark={v.dark}
            ganttDurMs={v.ganttDurMs}
            visibleSides={v.visibleSides}
            all={v.all}
            sideTime={v.sideTime}
            selectedId={v.selectedId}
            onSelectDet={(id) => v.selectDet(id)}
            setStaged={v.setStaged}
            setDetections={v.setDetections}
          />
          <VerificationFrameGallery
            dark={v.dark}
            visibleSides={v.visibleSides}
            items={v.galleryItems}
            sideTime={v.sideTime}
            onSelectAt={(id, ts) => {
              v.selectDet(id, true, ts);
              // The video and timeline are at the top of the page, so bring them into view to show the jump.
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
          />
        </Col>
        <VerificationInspectorColumn
          event={event}
          dark={v.dark}
          labelStudio={v.labelStudio}
          saving={v.saving}
          selected={v.selected}
          setSelectedId={v.setSelectedId}
          lsJobs={v.lsJobs}
          detections={v.detections}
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
          saveStagedBar={v.saveStagedBar}
          commentText={v.commentText}
          setCommentText={v.setCommentText}
          handleComment={v.handleComment}
        />
      </Row>
      <VerificationModals
        event={event}
        clipOpen={v.clipOpen}
        setClipOpen={v.setClipOpen}
        vlmOpen={v.vlmOpen}
        setVlmOpen={v.setVlmOpen}
        analyzing={v.analyzing}
        runVlm={v.runVlm}
        sparkModelVersion={v.sparkResult?.model_version ?? null}
        aiDets={v.aiDets}
        stagedCount={v.staged.length}
        detections={v.detections}
        vlmEvidenceFor={v.vlmEvidenceFor}
      />
    </PageContainer>
  );
}

function Centered({ children }: { children: ReactNode }) {
  return (
    <div style={{ display: "flex", justifyContent: "center", padding: 48 }}>{children}</div>
  );
}