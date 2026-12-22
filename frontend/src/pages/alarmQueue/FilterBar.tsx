import { CloseCircleFilled, DownOutlined, FilterOutlined, SearchOutlined } from "@ant-design/icons";
import { Button, Checkbox, DatePicker, Input, Popover, Select, theme } from "antd";
import type { Dayjs } from "dayjs";
import { useMemo, useState, type ReactNode } from "react";

/**
 * The Alarm Queue's search and filters on one row: the basic fields are always on show, the rest
 * open from "More filters", which counts the ones in use. Each control is named inside its own
 * box. A list field reads as plain text ("Line  All", "Line  TML", "Line  3 selected") and opens
 * a checkbox list with search; the media field is one choice; the date is a range.
 */

type Option = { value: string; label: string };

export type FilterField = {
  /** The page already shows this value (the status tabs), so "More filters" does not count it. */
  shownElsewhere?: boolean;
} & (
  | { key: string; label: string; kind: "multi"; options: Option[]; value: string[] }
  | { key: string; label: string; kind: "single"; options: Option[]; value: string | undefined }
  | {
      key: string;
      label: string;
      kind: "date";
      value: [Dayjs | null, Dayjs | null] | null;
      min?: Dayjs;
      max?: Dayjs;
    }
);

type Props = {
  fields: FilterField[];
  /** Keys of the fields that stay on the bar; the others go under "More filters". */
  basic: string[];
  /** The search box, at the start of the bar. */
  search?: ReactNode;
  onMulti: (key: string, value: string[]) => void;
  onSingle: (key: string, value: string | undefined) => void;
  onDate: (key: string, value: [Dayjs | null, Dayjs | null] | null) => void;
  onClearAll: () => void;
};

const isActive = (f: FilterField) =>
  f.kind === "multi" ? f.value.length > 0 : f.kind === "single" ? f.value !== undefined : Boolean(f.value?.[0] || f.value?.[1]);

/** Width of each control on the bar, so it keeps its shape as values are picked. */
const WIDTHS: Record<string, number> = {
  line: 190,
  train: 170,
  date: 270,
};

const prefix = (label: string) => <span className="aq-filter-label">{label}</span>;

/** A list field: a box with a text summary that opens a checkbox list. */
function MultiFilter({
  field,
  width,
  onChange,
}: {
  field: Extract<FilterField, { kind: "multi" }>;
  width: number | string;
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
    <div style={{ width: typeof width === "number" ? Math.max(width, 240) : 240 }}>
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

export function FilterBar({ fields, basic, search, onMulti, onSingle, onDate, onClearAll }: Props) {
  const [moreOpen, setMoreOpen] = useState(false);
  const anyActive = fields.some(isActive);
  const shown = fields.filter((f) => basic.includes(f.key));
  const more = fields.filter((f) => !basic.includes(f.key));
  const moreActive = more.filter((f) => isActive(f) && !f.shownElsewhere).length;

  const control = (f: FilterField, width: number | string) => {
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
  };

  return (
    <div className="aq-filterbar">
      {search}
      {shown.map((f) => control(f, WIDTHS[f.key] ?? 180))}

      {more.length > 0 && (
        <Popover
          trigger="click"
          placement="bottomRight"
          arrow={false}
          open={moreOpen}
          onOpenChange={setMoreOpen}
          content={<div className="aq-more-filters">{more.map((f) => control(f, "100%"))}</div>}
        >
          <Button
            icon={<FilterOutlined />}
            type={moreActive > 0 ? "primary" : "default"}
            ghost={moreActive > 0}
            aria-expanded={moreOpen}
          >
            {moreActive > 0 ? `More filters (${moreActive})` : "More filters"}
          </Button>
        </Popover>
      )}

      {anyActive && (
        <Button size="small" type="link" onClick={onClearAll} style={{ paddingInline: 4 }}>
          Clear all
        </Button>
      )}
    </div>
  );
}
