import { Checkbox, Modal } from "antd";
import { useEffect, useState } from "react";
import "./trainingData.css";

type Camera = "left" | "right";
const CAMERA_NAME: Record<Camera, string> = { left: "Left", right: "Right" };
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** What the dialog needs of an alarm. */
export interface Sendable {
  alarm_id: string;
  source_alarm_id: string;
  videos: Camera[];
}

/** Choose the cameras, see exactly what will go, then send. */
export function SendModal({
  alarms,
  onCancel,
  onSend,
  busy,
}: {
  alarms: Sendable[] | null;
  onCancel: () => void;
  onSend: (cameras: Camera[]) => Promise<void>;
  busy: boolean;
}) {
  const [cameras, setCameras] = useState<Camera[]>([]);
  useEffect(() => setCameras([]), [alarms]);
  const list = alarms ?? [];
  const missing = (c: Sendable) => cameras.filter((cam) => !c.videos.includes(cam));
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
