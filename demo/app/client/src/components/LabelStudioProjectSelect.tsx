import { ExportOutlined } from "@ant-design/icons";
import { Button, Select, Space, Typography } from "antd";
import { useLabelStudioProjects } from "../hooks/useLabelStudioProjects";

type Props = {
  value?: number | null;
  onChange?: (projectId: number | null) => void;
  showOpenLink?: boolean;
  size?: "small" | "middle" | "large";
  /** Horizontal alignment of label + select (default start). */
  align?: "start" | "center";
  /** One-line variant: the label sits inside the box, to the left of the select. */
  inline?: boolean;
};

/** Shared Label Studio target project picker (default MTR_demo). */
export function LabelStudioProjectSelect({
  value: controlledValue,
  onChange,
  showOpenLink = true,
  size = "middle",
  align = "start",
  inline = false,
}: Props) {
  const internal = useLabelStudioProjects();
  const useControlled = controlledValue !== undefined && onChange !== undefined;
  const projectId = useControlled ? controlledValue : internal.projectId;
  const setProjectId = useControlled ? onChange : internal.setProjectId;
  const catalog = internal.catalog;
  const openUrl =
    catalog?.label_studio_url && projectId
      ? `${catalog.label_studio_url}/projects/${projectId}/data`
      : null;

  if (!catalog) {
    return (
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        Loading Label Studio projects…
      </Typography.Text>
    );
  }

  if (!catalog.projects.length) {
    return (
      <Typography.Text type="warning" style={{ fontSize: 12 }}>
        No Label Studio projects found
        {catalog.error ? `: ${catalog.error}` : ""}. Run{" "}
        <code>.venv-labelstudio/bin/python ai/scripts/setup_labelstudio_mtr_demo_project.py</code>{" "}
        and restart the OACS server.
      </Typography.Text>
    );
  }

  if (inline) {
    return (
      <Space.Compact>
        <span
          style={{
            display: "inline-flex",
            alignItems: "center",
            padding: "0 11px",
            border: "1px solid #d9d9d9",
            borderInlineEnd: 0,
            borderRadius: "6px 0 0 6px",
            background: "rgba(0,0,0,0.02)",
            color: "rgba(0,0,0,0.65)",
            fontSize: 13,
            whiteSpace: "nowrap",
          }}
        >
          Send incorrect detections to
        </span>
        <Select
          size={size}
          style={{ width: 180 }}
          placeholder="Label Studio project"
          value={projectId ?? undefined}
          onChange={(id) => setProjectId(id)}
          options={catalog.projects.map((p) => ({
            value: p.id,
            label:
              p.title.toLowerCase() === catalog.default_project_title.toLowerCase()
                ? `${p.title} (default)`
                : p.title,
          }))}
        />
      </Space.Compact>
    );
  }

  const centered = align === "center";

  return (
    <Space
      direction="vertical"
      size={4}
      style={{
        width: "100%",
        alignItems: centered ? "center" : "stretch",
      }}
    >
      <Typography.Text
        type="secondary"
        style={{ fontSize: 12, display: "block", textAlign: centered ? "center" : "start", width: "100%" }}
      >
        Send incorrect detections to
      </Typography.Text>
      <Space.Compact style={{ width: "100%", maxWidth: centered ? 280 : undefined }}>
        <Select
          size={size}
          style={{ flex: 1, minWidth: 0 }}
          placeholder="Label Studio project"
          value={projectId ?? undefined}
          onChange={(id) => setProjectId(id)}
          options={catalog.projects.map((p) => ({
            value: p.id,
            label:
              p.title.toLowerCase() === catalog.default_project_title.toLowerCase()
                ? `${p.title} (default)`
                : p.title,
          }))}
        />
        {showOpenLink && openUrl && (
          <Button
            size={size}
            icon={<ExportOutlined />}
            href={openUrl}
            target="_blank"
            rel="noreferrer"
          />
        )}
      </Space.Compact>
      {catalog.error && catalog.import_ready && (
        <Typography.Text type="warning" style={{ fontSize: 11 }}>
          {catalog.error}
        </Typography.Text>
      )}
    </Space>
  );
}

export { useLabelStudioProjects };