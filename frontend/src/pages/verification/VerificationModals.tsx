import { Alert, Button, Descriptions, Modal } from "antd";
import type { EventView } from "../../api";
import { contextSectionTitle, formatQueueAiLabel, modelArcText } from "../../constants";
import { cls, type Det } from "./mapEventToDetections";
import { fmtTimelineMs } from "./fmt";

export interface VerificationModalsProps {
  event: EventView;
  clipOpen: boolean;
  setClipOpen: (open: boolean) => void;
  vlmOpen: boolean;
  setVlmOpen: (open: boolean) => void;
  analyzing: boolean;
  runVlm: () => Promise<void>;
  canRunAi: boolean;
  sparkModelVersion: string | null;
  aiDets: Det[];
  stagedCount: number;
  detections: Det[];
  vlmEvidenceFor: (d: Det) => string;
}

export function VerificationModals(props: VerificationModalsProps) {
  const {
    event,
    clipOpen,
    setClipOpen,
    vlmOpen,
    setVlmOpen,
    analyzing,
    runVlm,
    canRunAi,
    sparkModelVersion,
    aiDets,
    stagedCount,
    detections,
    vlmEvidenceFor,
  } = props;

  return (
    <>
      <Modal open={clipOpen} onCancel={() => setClipOpen(false)} footer={null} title={`Event ${event.event_id}`}>
        <Descriptions column={1} size="small" bordered>
          <Descriptions.Item label="Event ID">{event.event_id}</Descriptions.Item>
          <Descriptions.Item label="Context">{contextSectionTitle(event.context_label)}</Descriptions.Item>
          <Descriptions.Item label="Spark model">{sparkModelVersion || "—"}</Descriptions.Item>
          <Descriptions.Item label="AI label">{formatQueueAiLabel(event)}</Descriptions.Item>
          <Descriptions.Item label="Detection verdict">
            <b>{event.detection_verdict ?? "—"}</b>
          </Descriptions.Item>
          <Descriptions.Item label="Verdicts">
            {aiDets.filter((d) => d.verdict).length}/{aiDets.length} verified · {stagedCount} staged
          </Descriptions.Item>
        </Descriptions>
      </Modal>

      <Modal
        open={vlmOpen}
        onCancel={() => setVlmOpen(false)}
        title="AI Validation"
        footer={[
          canRunAi && <Button key="rerun" loading={analyzing} onClick={() => void runVlm()}>
            Re-run
          </Button>,
          <Button key="close" type="primary" onClick={() => setVlmOpen(false)}>
            Close
          </Button>,
        ]}
      >
        {(["left", "right"] as const).map((side) => {
          const s = event.model_prediction.sides?.[side];
          if (!s) return null;
          return (
            <Alert
              key={side}
              type={s.arc ? "success" : "info"}
              showIcon
              style={{ marginBottom: 8 }}
              message={`${side === "left" ? "L" : "R"}: ${modelArcText(s.arc)}${s.evidence ? ` — ${s.evidence}` : ""}`}
            />
          );
        })}
        {detections
          .filter((d) => d.kind === "ai" && cls(d.classId).spark)
          .map((d) => (
            <Alert
              key={d.id}
              type={d.vlm === "notholds" ? "error" : "success"}
              showIcon
              style={{ marginBottom: 8 }}
              message={
                <span>
                  <b>{cls(d.classId).name}</b> {d.side} {fmtTimelineMs(d.start)}–{fmtTimelineMs(d.end)} —{" "}
                  {d.vlm === "notholds" ? "does not hold" : d.vlm === "holds" ? "holds" : "not run"}:{" "}
                  {vlmEvidenceFor(d) || "—"}
                </span>
              }
            />
          ))}
      </Modal>
    </>
  );
}