import {
  CheckCircleFilled,
  CloseOutlined,
  InboxOutlined,
  PictureOutlined,
  VideoCameraOutlined,
} from "@ant-design/icons";
import { Alert, App, Button, Modal, Skeleton, Spin, Upload, theme } from "antd";
import dayjs from "dayjs";
import { useEffect, useState, type CSSProperties } from "react";
import {
  fetchAlarm,
  mediaUrl,
  uploadAlarmMedia,
  type AlarmDetail,
  type AlarmMedia,
  type AlarmSummary,
} from "../api";
import "./addAlarmFiles.css";

type Kind = "video" | "image";
type Camera = "left" | "right";
interface Slot {
  kind: Kind;
  camera: Camera;
  label: string;
}

/** The files an alarm should have, in reading order: a row of videos, then a row of images. */
const SLOTS: Slot[] = [
  { kind: "video", camera: "left", label: "Left video" },
  { kind: "video", camera: "right", label: "Right video" },
  { kind: "image", camera: "left", label: "Left image" },
  { kind: "image", camera: "right", label: "Right image" },
];
const MAX_MB = 200;

const files = (n: number) => `${n} file${n === 1 ? "" : "s"}`;
const fileSize = (bytes: number) =>
  bytes >= 1024 ** 2 ? `${(bytes / 1024 ** 2).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;

const fileFor = (alarm: AlarmDetail, { kind, camera }: Slot): AlarmMedia | undefined =>
  alarm.media.find((m) => m.kind === kind && m.camera === camera && m.variant === "original");

/** How many of its four files an alarm lacks. */
export const missingFileCount = (alarm: AlarmDetail) => SLOTS.filter((slot) => !fileFor(alarm, slot)).length;

/** What a file is, from its first bytes as the server does: a name can say anything. */
async function kindOf(file: File): Promise<Kind | null> {
  const start = new Uint8Array(await file.slice(0, 12).arrayBuffer());
  if (start[0] === 0xff && start[1] === 0xd8 && start[2] === 0xff) return "image";
  if (String.fromCharCode(...start.slice(4, 8)) === "ftyp") return "video";
  return null;
}

interface Props {
  /** The alarm to add files to; null keeps the dialog closed. */
  alarm: AlarmSummary | null;
  onClose: () => void;
  /** Called once, as the dialog closes, if any file was added. */
  onAdded: () => void;
}

/**
 * Shows an alarm's four files and lets the user add the missing ones. Files are chosen and
 * previewed first, then added together, because an added file cannot be replaced.
 */
export function AddAlarmFilesModal({ alarm, onClose, onAdded }: Props) {
  const { message } = App.useApp();
  const { token } = theme.useToken();
  const [detail, setDetail] = useState<AlarmDetail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  // By slot label.
  const [chosen, setChosen] = useState<Record<string, File>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [uploading, setUploading] = useState<string | null>(null);
  const [added, setAdded] = useState(false);
  const id = alarm?.id;

  useEffect(() => {
    // Closing keeps what is shown until the dialog has faded out.
    if (!id) return;
    setDetail(null);
    setLoadError(null);
    setChosen({});
    setErrors({});
    setAdded(false);
    let current = true;
    fetchAlarm(id).then(
      (d) => current && setDetail(d),
      (e: Error) => current && setLoadError(e.message),
    );
    return () => {
      current = false;
    };
  }, [id]);

  const setError = (label: string, text: string | null) =>
    setErrors(({ [label]: _, ...rest }) => (text ? { ...rest, [label]: text } : rest));
  const unchoose = (label: string) => setChosen(({ [label]: _, ...rest }) => rest);

  const choose = async (slot: Slot, file: File) => {
    const kind = await kindOf(file).catch(() => null);
    if (kind !== slot.kind) {
      setError(slot.label, slot.kind === "video" ? "Choose an MP4 video" : "Choose a JPEG image");
    } else if (file.size > MAX_MB * 1024 ** 2) {
      setError(slot.label, `The file is larger than ${MAX_MB} MB`);
    } else {
      setError(slot.label, null);
      setChosen((c) => ({ ...c, [slot.label]: file }));
    }
  };

  const close = (anyAdded = added) => {
    onClose();
    if (anyAdded) onAdded();
  };

  const addAll = async () => {
    if (!id) return;
    let ok = 0;
    let failed = 0;
    for (const slot of SLOTS) {
      const file = chosen[slot.label];
      if (!file) continue;
      setUploading(slot.label);
      setError(slot.label, null);
      try {
        setDetail(await uploadAlarmMedia(id, slot.camera, file));
        unchoose(slot.label);
        setAdded(true);
        ok += 1;
      } catch (e) {
        setError(slot.label, `Not attached: ${(e as Error).message}`);
        failed += 1;
      }
    }
    setUploading(null);
    if (ok) message.success(`${files(ok)} attached`);
    if (!failed) close(ok > 0);
  };

  const missing = detail ? missingFileCount(detail) : 0;
  const count = Object.keys(chosen).length;
  const busy = uploading !== null;
  const vars = {
    "--af-border": token.colorBorderSecondary,
    "--af-text-2": token.colorTextSecondary,
    "--af-text-3": token.colorTextTertiary,
    "--af-primary": token.colorPrimary,
    "--af-success": token.colorSuccess,
    "--af-error": token.colorError,
    "--af-mask": token.colorBgMask,
  } as CSSProperties;

  return (
    <Modal
      open={!!alarm}
      width={920}
      centered
      onCancel={() => close()}
      closable={!busy}
      maskClosable={!busy && !count}
      keyboard={!busy}
      title={<span style={{ fontSize: 20, lineHeight: "28px" }}>{detail && !missing ? "Alarm Media" : "Attach Media"}</span>}
      footer={
        <div className="af-footer" style={vars}>
          <Button size="large" disabled={busy} onClick={() => close()}>
            {detail && !missing ? "Close" : "Cancel"}
          </Button>
          {missing > 0 && (
            <Button size="large" type="primary" disabled={!count} loading={busy} onClick={() => void addAll()}>
              {count ? `Attach ${files(count)}` : "Attach files"}
            </Button>
          )}
        </div>
      }
    >
      <div style={vars}>
        {alarm && (
          <p className="af-lede">
            Alarm {alarm.source_alarm_id} · {alarm.train_no} · {dayjs(alarm.occurred_at).format("D MMM YYYY, HH:mm")}
            {detail && (
              <>
                {" · "}
                <strong style={{ color: missing ? token.colorWarningText : token.colorSuccessText }}>
                  {missing ? `${missing} of ${SLOTS.length} files missing` : "All files are here"}
                </strong>
              </>
            )}
          </p>
        )}
        {loadError ? (
          <Alert type="error" showIcon message="Could not load the alarm" description={loadError} />
        ) : !detail ? (
          <Skeleton active paragraph={{ rows: 8 }} />
        ) : (
          <div className="af-grid">
            {SLOTS.map((slot) => (
              <FileSlot
                key={slot.label}
                slot={slot}
                here={fileFor(detail, slot)}
                file={chosen[slot.label]}
                error={errors[slot.label]}
                uploading={uploading === slot.label}
                disabled={busy}
                onChoose={(file) => void choose(slot, file)}
                onRemove={() => {
                  unchoose(slot.label);
                  setError(slot.label, null);
                }}
              />
            ))}
          </div>
        )}
      </div>
    </Modal>
  );
}

/** One of the four files: the one that is here, the one chosen, or a place to drop one. */
function FileSlot({
  slot,
  here,
  file,
  error,
  uploading,
  disabled,
  onChoose,
  onRemove,
}: {
  slot: Slot;
  here?: AlarmMedia;
  file?: File;
  error?: string;
  uploading: boolean;
  disabled: boolean;
  onChoose: (file: File) => void;
  onRemove: () => void;
}) {
  const video = slot.kind === "video";
  return (
    <section aria-label={slot.label}>
      <div className="af-slot-head">
        {video ? <VideoCameraOutlined /> : <PictureOutlined />}
        <span className="af-slot-name">{slot.label}</span>
        {here ? (
          <span className="af-here">
            <CheckCircleFilled /> Here · {fileSize(here.size_bytes)}
          </span>
        ) : file ? (
          <span className="af-ready">Ready to attach</span>
        ) : (
          <span className="af-missing">Missing</span>
        )}
      </div>
      {here ? (
        <div className="af-frame">
          <Preview kind={slot.kind} src={mediaUrl(here.url)} label={slot.label} />
        </div>
      ) : file ? (
        <>
          <div className="af-frame af-frame-chosen">
            <ChosenPreview kind={slot.kind} file={file} label={slot.label} />
            {uploading && (
              <div className="af-busy">
                <Spin size="large" />
              </div>
            )}
          </div>
          <div className="af-file">
            <span className="af-file-name" title={file.name}>
              {file.name}
            </span>
            <span>{fileSize(file.size)}</span>
            <Button
              type="text"
              size="small"
              icon={<CloseOutlined />}
              aria-label={`Remove ${file.name}`}
              disabled={disabled}
              onClick={onRemove}
            />
          </div>
        </>
      ) : (
        <div className="af-drop">
          <Upload.Dragger
            accept={video ? "video/mp4,.mp4" : "image/jpeg,.jpg,.jpeg"}
            showUploadList={false}
            disabled={disabled}
            beforeUpload={(f) => {
              onChoose(f);
              return false;
            }}
          >
            <InboxOutlined className="af-drop-icon" />
            <div className="af-drop-title">
              Drop the {slot.label.toLowerCase()} here, or <span className="af-link">browse</span>
            </div>
            <div className="af-drop-hint">
              {video ? "MP4" : "JPEG"}, up to {MAX_MB} MB
            </div>
          </Upload.Dragger>
        </div>
      )}
      {error && (
        <div role="alert" className="af-error">
          {error}
        </div>
      )}
    </section>
  );
}

function Preview({ kind, src, label }: { kind: Kind; src: string; label: string }) {
  return kind === "video" ? (
    <video src={src} aria-label={label} controls muted playsInline preload="metadata" />
  ) : (
    <img src={src} alt={label} />
  );
}

/** A file still on the user's computer. */
function ChosenPreview({ kind, file, label }: { kind: Kind; file: File; label: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    const url = URL.createObjectURL(file);
    setSrc(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return src ? <Preview kind={kind} src={src} label={label} /> : null;
}
