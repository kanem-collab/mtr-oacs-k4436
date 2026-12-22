import { CloseCircleFilled, DownOutlined, SearchOutlined } from "@ant-design/icons";
import { Button, Checkbox, DatePicker, Input, Popover, Select, theme } from "antd";
import type { Dayjs } from "dayjs";
import { useMemo, useState, type ReactNode } from "react";

/**
 * The Alarm Queue's filters: one control per field, always on show, each named inside its own
 * box. A list field reads as plain text ("Line  All", "Line  TML", "Line  3 selected") and opens
 * a checkbox list with search; the media field is one choice; the date is a range.
 */

type Option = { value: string; label: string };

export type FilterField =
  | { key: string; label: string; kind: "text"; placeholder: string; value: string }
  | { key: string; label: string; kind: "multi"; options: Option[]; value: string[] }
  | { key: string; label: string; kind: "single"; options: Option[]; value: string | undefined }
  | {
      key: string;
      label: string;
      kind: "date";
      value: [Dayjs | null, Dayjs | null] | null;
      min?: Dayjs;
      max?: Dayjs;
    };

type Props = {
  fields: FilterField[];
  onMulti: (key: string, value: string[]) => void;
  onSingle: (key: string, value: string | undefined) => void;
  onDate: (key: string, value: [Dayjs | null, Dayjs | null] | null) => void;
  onText?: (key: string, value: string) => void;
  onClearAll: () => void;
  /** Shown at the right of the bar. */
  extra?: ReactNode;
};

const isActive = (f: FilterField) =>
  f.kind === "text"
    ? f.value.trim() !== ""
    : f.kind === "multi" ? f.value.length > 0 : f.kind === "single" ? f.value !== undefined : Boolean(f.value?.[0] || f.value?.[1]);

/** Width of each field's control, so the bar keeps its shape as values are picked. */
const WIDTHS: Record<string, number> = {
  alarm: 190,
  line: 190,
  train: 170,
  date: 270,
  fault_type: 210,
  fault_section: 230,
  track: 150,
  grade: 150,
  status: 170,
  context_label: 200,
  media_complete: 180,
};

const prefix = (label: string) => <span className="aq-filter-label">{label}</span>;

/** A list field: a box with a text summary that opens a checkbox list. */
function MultiFilter({
  field,
  width,
  onChange,
}: {
  field: Extract<FilterField, { kind: "multi" }>;
  width: number;
  onChange: (value: string[]) => void;
}) {
  const { token } = theme.useToken();
  const [open, setOpen] = useState(false);
  const [hover, setHover] = useState(false);
  const [q, setQ] = useState("");

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return needle ? field.options.filter((o) => o.label.toLowerCase().includes(needle)) : field.options;
  }, [field.options, q]);

  const selected = new Set(field.value);
  const labelOf = (v: string) => field.options.find((o) => o.value === v)?.label ?? v;
  const summary =
    field.value.length === 0 ? null : field.value.length === 1 ? labelOf(field.value[0]) : `${field.value.length} selected`;

  const toggle = (v: string) =>
    onChange(selected.has(v) ? field.value.filter((x) => x !== v) : [...field.value, v]);
  // "Select all" adds what the search shows to what is already picked.
  const selectShown = () => onChange([...new Set([...field.value, ...shown.map((o) => o.value)])]);

  const borderColor = open ? token.colorPrimary : hover ? token.colorPrimaryHover : token.colorBorder;

  const panel = (
    <div style={{ width: Math.max(width, 240) }}>
      {field.options.length > 7 && (
        <div style={{ padding: 8, borderBottom: `1px solid ${token.colorSplit}` }}>
          <Input
            autoFocus
            allowClear
            size="small"
            prefix={<SearchOutlined style={{ color: token.colorTextQuaternary }} />}
            placeholder={`Search ${field.label.toLowerCase()}`}
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>
      )}
      <div style={{ maxHeight: 280, overflowY: "auto", padding: 4 }}>
        {shown.length === 0 ? (
          <div style={{ padding: "8px 10px", color: token.colorTextTertiary }}>No matches</div>
        ) : (
          shown.map((o) => (
            <label key={o.value} className="aq-ms-option">
              <Checkbox checked={selected.has(o.value)} onChange={() => toggle(o.value)} />
              <span className="aq-ellipsis">{o.label}</span>
            </label>
          ))
        )}
      </div>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          padding: "6px 8px",
          borderTop: `1px solid ${token.colorSplit}`,
        }}
      >
        <Button size="small" type="link" onClick={selectShown} disabled={shown.length === 0}>
          Select all
        </Button>
        <Button size="small" type="link" onClick={() => onChange([])} disabled={field.value.length === 0}>
          Clear
        </Button>
      </div>
    </div>
  );

  return (
    <Popover
      trigger="click"
      placement="bottomLeft"
      arrow={false}
      open={open}
      onOpenChange={(o) => {
        setOpen(o);
        if (!o) setQ("");
      }}
      content={panel}
      styles={{ body: { padding: 0 } }}
    >
      <button
        type="button"
        className="aq-ms"
        aria-haspopup="listbox"
        aria-expanded={open}
        onMouseEnter={() => setHover(true)}
        onMouseLeave={() => setHover(false)}
        style={{
          width,
          borderColor,
          borderRadius: token.borderRadius,
          background: token.colorBgContainer,
          boxShadow: open ? `0 0 0 2px ${token.controlOutline}` : undefined,
        }}
      >
        {prefix(field.label)}
        <span
          className="aq-ellipsis"
          style={{ flex: 1, textAlign: "start", color: summary ? token.colorText : token.colorTextPlaceholder }}
        >
          {summary ?? "All"}
        </span>
        {summary && hover ? (
          <CloseCircleFilled
            role="button"
            aria-label={`Clear ${field.label} filter`}
            style={{ color: token.colorTextQuaternary, fontSize: 12 }}
            onClick={(e) => {
              e.stopPropagation();
              onChange([]);
            }}
          />
        ) : (
          <DownOutlined style={{ color: token.colorTextQuaternary, fontSize: 10 }} />
        )}
      </button>
    </Popover>
  );
}

export function FilterBar({ fields, onMulti, onSingle, onDate, onText, onClearAll, extra }: Props) {
  const anyActive = fields.some(isActive);

  return (
    <div className="aq-filterbar">
      {fields.map((f) => {
        const width = WIDTHS[f.key] ?? 180;
        if (f.kind === "text") {
          return (
            <Input
              key={f.key}
              allowClear
              prefix={prefix(f.label)}
              placeholder={f.placeholder}
              value={f.value}
              onChange={(e) => onText?.(f.key, e.target.value)}
              aria-label={`${f.label} filter`}
              style={{ width }}
            />
          );
        }
        if (f.kind === "date") {
          return (
            <DatePicker.RangePicker
              key={f.key}
              prefix={prefix(f.label)}
              value={f.value}
              minDate={f.min}
              maxDate={f.max}
              onChange={(v) => onDate(f.key, v)}
              placeholder={["Start", "End"]}
              allowEmpty={[true, true]}
              style={{ width }}
            />
          );
        }
        if (f.kind === "single") {
          return (
            <Select
              key={f.key}
              allowClear
              prefix={prefix(f.label)}
              placeholder="All"
              options={f.options}
              value={f.value}
              onChange={(v?: string) => onSingle(f.key, v)}
              style={{ width }}
              popupMatchSelectWidth={false}
            />
          );
        }
        return <MultiFilter key={f.key} field={f} width={width} onChange={(v) => onMulti(f.key, v)} />;
      })}

      {anyActive && (
        <Button size="small" type="link" onClick={onClearAll} style={{ paddingInline: 4 }}>
          Clear all
        </Button>
      )}

      {extra && <div style={{ marginInlineStart: "auto", display: "flex", gap: 8 }}>{extra}</div>}
    </div>
  );
}
