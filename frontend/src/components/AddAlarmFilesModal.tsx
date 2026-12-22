import { CheckOutlined, UploadOutlined } from "@ant-design/icons";
import { App, Button, Modal, Skeleton, Typography, Upload } from "antd";
import { useEffect, useState } from "react";
import { fetchAlarm, uploadAlarmMedia, type AlarmDetail, type AlarmSummary } from "../api";

const SLOTS = [
  { kind: "video", camera: "left", label: "Left video" },
  { kind: "video", camera: "right", label: "Right video" },
  { kind: "image", camera: "left", label: "Left image" },
  { kind: "image", camera: "right", label: "Right image" },
] as const;

interface Props {
  /** The alarm to add files to; null keeps the dialog closed. */
  alarm: AlarmSummary | null;
  onClose: () => void;
  onAdded: () => void;
}

/** Shows which of an alarm's four files are here, and lets the user add the missing ones. */
export function AddAlarmFilesModal({ alarm, onClose, onAdded }: Props) {
  const { message } = App.useApp();
  const [detail, setDetail] = useState<AlarmDetail | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const id = alarm?.id;

  useEffect(() => {
    setDetail(null);
    if (!id) return;
    let current = true;
    fetchAlarm(id).then(
      (d) => current && setDetail(d),
      (e: Error) => current && void message.error(`Could not load the alarm: ${e.message}`),
    );
    return () => {
      current = false;
    };
  }, [id, message]);

  const add = async (label: string, camera: "left" | "right", file: File) => {
    if (!id) return;
    setBusy(label);
    try {
      setDetail(await uploadAlarmMedia(id, camera, file));
      message.success(`${label} added`);
      onAdded();
    } catch (e) {
      message.error(`${label} not added: ${(e as Error).message}`);
    } finally {
      setBusy(null);
    }
  };

  return (
    <Modal
      title={`Files of alarm ${alarm?.source_alarm_id ?? ""}`}
      open={!!alarm}
      onCancel={onClose}
      closable={!busy}
      maskClosable={!busy}
      footer={<Button disabled={!!busy} onClick={onClose}>Close</Button>}
      width={420}
    >
      {!detail ? (
        <Skeleton active />
      ) : (
        SLOTS.map(({ kind, camera, label }) => {
          const here = detail.media.some(
            (m) => m.kind === kind && m.camera === camera && m.variant === "original",
          );
          return (
            <div
              key={label}
              style={{ display: "flex", justifyContent: "space-between", alignItems: "center", height: 44 }}
            >
              <span>{label}</span>
              {here ? (
                <Typography.Text type="secondary">
                  <CheckOutlined /> Here
                </Typography.Text>
              ) : (
                <Upload
                  accept={kind === "video" ? "video/mp4,.mp4" : "image/jpeg,.jpg,.jpeg"}
                  showUploadList={false}
                  disabled={!!busy}
                  beforeUpload={(file) => {
                    void add(label, camera, file);
                    return false;
                  }}
                >
                  <Button size="small" icon={<UploadOutlined />} loading={busy === label} disabled={!!busy}>
                    {kind === "video" ? "Add MP4" : "Add JPEG"}
                  </Button>
                </Upload>
              )}
            </div>
          );
        })
      )}
    </Modal>
  );
}
