import {
  CloudUploadOutlined,
  InboxOutlined,
  SaveOutlined,
} from "@ant-design/icons";
import {
  Alert,
  App,
  Button,
  Input,
  Modal,
  Select,
  Space,
  Table,
  Tag,
  Typography,
} from "antd";
import { useRef, useState } from "react";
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
  const inputRef = useRef<HTMLInputElement>(null);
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

  const choose = (files: FileList | null) => {
    setSelected(Array.from(files ?? []));
  };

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
      message.success(`Staged ${res.files.length} file(s)`);
    } catch (e) {
      message.error(`Upload failed: ${(e as Error).message}`);
    } finally {
      setUploading(false);
    }
  };

  const patchRow = (fileId: string, patch: Partial<EditableFile>) => {
    setRows((cur) => cur.map((r) => (r.file_id === fileId ? { ...r, ...patch } : r)));
  };

  const buildImport = (): UploadImportRequest | null => {
    if (!batch) return null;
    const grouped = new Map<string, UploadImportRequest["groups"][number]>();
    for (const row of rows) {
      const event_id = row.event_id.trim();
      if (!event_id || row.side === "unknown") continue;
      const group = grouped.get(event_id) ?? { event_id, context_label: context };
      grouped.set(event_id, group);
      if (row.side === "left" && row.media_type === "video") group.left_video_id = row.file_id;
      if (row.side === "right" && row.media_type === "video") group.right_video_id = row.file_id;
      if (row.side === "left" && row.media_type === "image") group.left_image_id = row.file_id;
      if (row.side === "right" && row.media_type === "image") group.right_image_id = row.file_id;
    }
    return { batch_id: batch.batch_id, groups: Array.from(grouped.values()) };
  };

  const doImport = async () => {
    const payload = buildImport();
    if (!payload || payload.groups.length === 0) {
      message.warning("Assign at least one video or photo to an event before importing");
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

  const unassigned = rows.filter((r) => !r.event_id.trim() || r.side === "unknown").length;

  return (
    <Modal
      title="Upload demo media"
      open={open}
      onCancel={close}
      width={980}
      footer={[
        <Button key="cancel" onClick={close}>
          Cancel
        </Button>,
        <Button
          key="stage"
          icon={<CloudUploadOutlined />}
          loading={uploading}
          onClick={stage}
          disabled={!selected.length}
        >
          Upload & stage
        </Button>,
        <Button
          key="import"
          type="primary"
          icon={<SaveOutlined />}
          loading={importing}
          onClick={doImport}
          disabled={!batch}
        >
          Import selected events
        </Button>,
      ]}
    >
      <Space direction="vertical" style={{ width: "100%" }} size={16}>
        <div className="upload-drop" onClick={() => inputRef.current?.click()}>
          <InboxOutlined style={{ fontSize: 34, color: "#1677ff" }} />
          <Typography.Text strong>Click to choose MP4 videos or JPG/PNG photos</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            Files are staged first so you can fix left/right pairing before import.
          </Typography.Text>
          <input
            ref={inputRef}
            type="file"
            multiple
            accept="video/mp4,video/quicktime,image/jpeg,image/png"
            style={{ display: "none" }}
            onChange={(e) => choose(e.target.files)}
          />
        </div>

        {selected.length > 0 && !batch && (
          <Alert
            type="info"
            showIcon
            message={`${selected.length} file(s) selected`}
            description={selected.map((f) => f.name).join(", ")}
          />
        )}

        {batch && (
          <>
            <Space wrap>
              <Tag color="blue">Batch {batch.batch_id}</Tag>
              <Select
                value={context}
                onChange={setContext}
                options={CONTEXTS.map((c) => ({ value: c, label: c }))}
                style={{ width: 190 }}
              />
              {unassigned > 0 && <Tag color="warning">{unassigned} unassigned</Tag>}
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
                      <Typography.Text type="secondary" style={{ fontSize: 11 }}>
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
                      onChange={(e) => patchRow(row.file_id, { event_id: e.target.value })}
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
