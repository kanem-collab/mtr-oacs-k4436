import type { ReactNode } from "react";
import { ArrowLeftOutlined, InfoCircleOutlined, ThunderboltFilled } from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import { Button, Col, Empty, Row, Space, Spin, Tag, Typography } from "antd";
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
    <PageContainer
      header={{
        title: (
          <Space>
            <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => v.navigate("/queue")} />
            <span>Event {event.event_id}</span>
          </Space>
        ),
        breadcrumb: {
          items: [{ title: "OACS" }, { title: "Verification" }, { title: event.event_id }],
        },
      }}
      content={
        <Space>
          <Typography.Text strong style={{ fontSize: 15 }}>
            {formatQueueAiLabel(event)}
          </Typography.Text>
          {v.eventVerified ? <Tag color="success">● VERIFIED</Tag> : <Tag color="error">● NOT VERIFIED</Tag>}
        </Space>
      }
      extra={[
        <Button key="validate-all" loading={v.saving} onClick={v.confirmSetAllCorrect}>
          Validate everything
        </Button>,
        <Button key="vlm" icon={<ThunderboltFilled />} loading={v.analyzing} onClick={() => void v.runVlm()}>
          AI Validation
        </Button>,
        <Button key="spark" loading={v.detectingSpark} onClick={() => void v.runSparkDetection()}>
          Run spark detection
        </Button>,
        <Button key="info" icon={<InfoCircleOutlined />} onClick={() => v.setClipOpen(true)}>
          Clip info
        </Button>,
        <Button key="next" type="primary" loading={v.advancing} onClick={v.tryNext}>
          Next ▸
        </Button>,
      ]}
    >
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