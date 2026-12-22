import {
  CloudUploadOutlined,
  InboxOutlined,
  SaveOutlined,
} from "@ant-design/icons";
import {
  App,
  Button,
  Input,
  Modal,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  Upload,
  type UploadFile,
} from "antd";
import { useMemo, useState } from "react";
import {
  importDemoMedia,
  uploadDemoMedia,
  type UploadBatch,
  type UploadImportRequest,
  type UploadStagedFile,
} from "../api";
import { CONTEXTS } from "../constants";

interface Props {
  open: boolean;
  onClose: () => void;
  onImported?: (eventIds: string[]) => void;
}

interface EditableFile extends UploadStagedFile {
  event_id: string;
  side: "left" | "right" | "unknown";
}

function fileLabel(file: UploadStagedFile): string {
  return `${file.original_name} (${file.media_type})`;
}

export function UploadDemoMediaModal({ open, onClose, onImported }: Props) {
  const { message } = App.useApp();
  const [selected, setSelected] = useState<File[]>([]);
  const [uploading, setUploading] = useState(false);
  const [importing, setImporting] = useState(false);
  const [batch, setBatch] = useState<UploadBatch | null>(null);
  const [rows, setRows] = useState<EditableFile[]>([]);
  const [context, setContext] = useState("Section Insulator");

  const reset = () => {
    setSelected([]);
    setBatch(null);
    setRows([]);
    setContext("Section Insulator");
  };

  const close = () => {
    reset();
    onClose();
  };

  // antd's list of chosen files, built from the File objects; nothing is sent until "Upload".
  const fileList = useMemo<UploadFile[]>(
    () =>
      selected.map((f, i) => ({
        uid: `${i}-${f.name}-${f.size}`,
        name: f.name,
        size: f.size,
        status: "done",
        originFileObj: f as UploadFile["originFileObj"],
      })),
    [selected],
  );

  const stage = async () => {
    if (!selected.length) {
      message.info("Choose videos or photos first");
      return;
    }
    setUploading(true);
    try {
      const res = await uploadDemoMedia(selected);
      setBatch(res);
      setRows(
        res.files.map((f) => ({
          ...f,
          event_id: f.proposed_event_id,
          side: f.inferred_side,
        })),
      );
      message.success(
        `Uploaded ${res.files.length} file(s): check their pairing below`,
      );
    } catch (e) {
      message.error(`Upload failed: ${(e as Error).message}`);
    } finally {
      setUploading(false);
    }
  };

  const patchRow = (fileId: string, patch: Partial<EditableFile>) => {
    setRows((cur) =>
      cur.map((r) => (r.file_id === fileId ? { ...r, ...patch } : r)),
    );
  };

  const buildImport = (): UploadImportRequest | null => {
    if (!batch) return null;
    const grouped = new Map<string, UploadImportRequest["groups"][number]>();
    for (const row of rows) {
      const event_id = row.event_id.trim();
      if (!event_id || row.side === "unknown") continue;
      const group = grouped.get(event_id) ?? {
        event_id,
        context_label: context,
      };
      grouped.set(event_id, group);
      if (row.side === "left" && row.media_type === "video")
        group.left_video_id = row.file_id;
      if (row.side === "right" && row.media_type === "video")
        group.right_video_id = row.file_id;
      if (row.side === "left" && row.media_type === "image")
        group.left_image_id = row.file_id;
      if (row.side === "right" && row.media_type === "image")
        group.right_image_id = row.file_id;
    }
    return { batch_id: batch.batch_id, groups: Array.from(grouped.values()) };
  };

  const doImport = async () => {
    const payload = buildImport();
    if (!payload || payload.groups.length === 0) {
      message.warning(
        "Assign at least one video or photo to an event before importing",
      );
      return;
    }
    setImporting(true);
    try {
      const res = await importDemoMedia(payload);
      message.success(`Imported ${res.imported} event(s)`);
      onImported?.(res.event_ids);
      close();
    } catch (e) {
      message.error(`Import failed: ${(e as Error).message}`);
    } finally {
      setImporting(false);
    }
  };

  const unassigned = rows.filter(
    (r) => !r.event_id.trim() || r.side === "unknown",
  ).length;
  const eventCount = buildImport()?.groups.length ?? 0;

  return (
    <Modal
      title="Upload demo media"
      open={open}
      onCancel={close}
      width={batch ? 980 : 520}
      footer={
        batch
          ? [
              <Button key="back" onClick={reset}>
                Start again
              </Button>,
              <Button
                key="import"
                type="primary"
                icon={<SaveOutlined />}
                loading={importing}
                onClick={doImport}
                disabled={eventCount === 0}
              >
                {eventCount === 1
                  ? "Import 1 alarm"
                  : `Import ${eventCount} alarms`}
              </Button>,
            ]
          : [
              <Button key="cancel" onClick={close}>
                Cancel
              </Button>,
              <Button
                key="stage"
                type="primary"
                icon={<CloudUploadOutlined />}
                loading={uploading}
                onClick={stage}
                disabled={!selected.length}
              >
                {selected.length
                  ? `Upload ${selected.length} file(s)`
                  : "Upload"}
              </Button>,
            ]
      }
    >
      <Space direction="vertical" style={{ width: "100%" }} size={16}>
        {!batch && (
          <>
            <Typography.Text type="secondary">
              Each alarm has up to four files: a video and a photo from the left
              and right cameras. You can check how they are paired before
              anything is imported.
            </Typography.Text>
            <Upload.Dragger
              height={322}
              multiple
              accept="video/mp4,video/quicktime,image/jpeg,image/png"
              fileList={fileList}
              beforeUpload={(_, files) => {
                setSelected((cur) => [
                  ...cur,
                  ...files.filter((f) => !cur.includes(f)),
                ]);
                return Upload.LIST_IGNORE;
              }}
              onRemove={(file) => {
                setSelected((cur) =>
                  cur.filter((f) => f !== file.originFileObj),
                );
                return false;
              }}
              showUploadList={{ showRemoveIcon: true }}
            >
              <p className="ant-upload-drag-icon">
                <InboxOutlined />
              </p>
              <p className="ant-upload-text">
                Drop videos and photos here, or click to choose
              </p>
              <p className="ant-upload-hint">MP4 videos, JPG or PNG photos</p>
            </Upload.Dragger>
          </>
        )}

        {batch && (
          <>
            <Space wrap align="center">
              <Typography.Text>Context</Typography.Text>
              <Select
                value={context}
                onChange={setContext}
                options={CONTEXTS.map((c) => ({ value: c, label: c }))}
                style={{ width: 190 }}
                aria-label="Context"
              />
              {unassigned > 0 && (
                <Tag color="warning">
                  {unassigned} file(s) need an event ID and side, or they are
                  left out
                </Tag>
              )}
            </Space>
            <Table
              size="small"
              rowKey="file_id"
              dataSource={rows}
              pagination={{ pageSize: 8 }}
              columns={[
                {
                  title: "File",
                  dataIndex: "original_name",
                  render: (_: string, row) => (
                    <Space direction="vertical" size={0}>
                      <Typography.Text>{fileLabel(row)}</Typography.Text>
                      <Typography.Text
                        type="secondary"
                        style={{ fontSize: 11 }}
                      >
                        {(row.size_bytes / 1024 / 1024).toFixed(1)} MB
                      </Typography.Text>
                    </Space>
                  ),
                },
                {
                  title: "Event ID",
                  width: 220,
                  render: (_, row) => (
                    <Input
                      value={row.event_id}
                      onChange={(e) =>
                        patchRow(row.file_id, { event_id: e.target.value })
                      }
                    />
                  ),
                },
                {
                  title: "Side",
                  width: 140,
                  render: (_, row) => (
                    <Select
                      value={row.side}
                      onChange={(side) => patchRow(row.file_id, { side })}
                      options={[
                        { value: "left", label: "Left" },
                        { value: "right", label: "Right" },
                        { value: "unknown", label: "Unknown" },
                      ]}
                      style={{ width: "100%" }}
                    />
                  ),
                },
                {
                  title: "Inference",
                  width: 140,
                  render: (_, row) => (
                    <Tag color={row.confidence > 0.5 ? "green" : "gold"}>
                      {row.inferred_side} {(row.confidence * 100).toFixed(0)}%
                    </Tag>
                  ),
                },
              ]}
            />
          </>
        )}
      </Space>
    </Modal>
  );
}
