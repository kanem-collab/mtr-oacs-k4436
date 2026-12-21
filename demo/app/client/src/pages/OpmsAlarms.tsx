import { ReloadOutlined } from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import {
  Alert,
  Button,
  Card,
  DatePicker,
  Descriptions,
  Drawer,
  Empty,
  Image,
  Select,
  Space,
  Spin,
  Table,
  Tag,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table/interface";
import dayjs, { type Dayjs } from "dayjs";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  backendUrl,
  fetchAlarm,
  fetchAlarmFilters,
  fetchAlarms,
  type AlarmDetail,
  type AlarmFilterOptions,
  type AlarmQuery,
  type AlarmSummary,
} from "../api";

const PAGE_SIZE = 50;

/** Filters kept in the page; `from` and `to` come from the date range. */
type Filters = Omit<AlarmQuery, "from" | "to" | "limit" | "cursor">;

const STATUS_COLORS: Record<string, string> = {
  unverified: "default",
  in_review: "blue",
  verified: "green",
  follow_up: "orange",
  closed: "purple",
};

const fmtTime = (iso: string) => dayjs(iso).format("YYYY-MM-DD HH:mm:ss");
const fmtNum = (n: number | null, unit?: string | null) =>
  n === null ? "—" : `${n}${unit ? ` ${unit}` : ""}`;
const options = (values: string[]) => values.map((v) => ({ value: v, label: v }));

const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err));

/**
 * The OPMS alarm queue, read from the OACS backend (`/api/v1/alarms`). Kept apart from the demo
 * server's AI queue (/queue) until the backend also carries the AI results and verdicts.
 */
export function OpmsAlarms() {
  const [filterOptions, setFilterOptions] = useState<AlarmFilterOptions | null>(null);
  const [filters, setFilters] = useState<Filters>({});
  const [range, setRange] = useState<[Dayjs | null, Dayjs | null] | null>(null);

  const [items, setItems] = useState<AlarmSummary[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Ignores answers to a request that a newer one has replaced.
  const requestSeq = useRef(0);

  const [openId, setOpenId] = useState<string | null>(null);

  const query = useMemo<AlarmQuery>(
    () => ({
      ...filters,
      from: range?.[0]?.format("YYYY-MM-DD"),
      to: range?.[1]?.format("YYYY-MM-DD"),
      limit: PAGE_SIZE,
    }),
    [filters, range],
  );

  const load = useCallback(
    async (cursor?: string) => {
      const seq = ++requestSeq.current;
      setLoading(true);
      setError(null);
      try {
        const page = await fetchAlarms({ ...query, cursor });
        if (seq !== requestSeq.current) return;
        setItems((prev) => (cursor ? [...prev, ...page.items] : page.items));
        setNextCursor(page.next_cursor);
      } catch (err) {
        if (seq === requestSeq.current) setError(errorText(err));
      } finally {
        if (seq === requestSeq.current) setLoading(false);
      }
    },
    [query],
  );

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    fetchAlarmFilters().then(setFilterOptions, (err) => setError(errorText(err)));
  }, []);

  const set = <K extends keyof Filters>(key: K, value: Filters[K]) =>
    setFilters((f) => ({ ...f, [key]: value }));

  // Trains offered are those of the chosen lines, or of every line.
  const trainOptions = useMemo(() => {
    const lines = filterOptions?.lines ?? [];
    const chosen = filters.line?.length ? lines.filter((l) => filters.line!.includes(l.code)) : lines;
    return options([...new Set(chosen.flatMap((l) => l.trains))].sort());
  }, [filterOptions, filters.line]);

  const lineName = useCallback(
    (code: string) => filterOptions?.lines.find((l) => l.code === code)?.name ?? code,
    [filterOptions],
  );

  const columns: ColumnsType<AlarmSummary> = [
    {
      title: "",
      dataIndex: "thumbnail_url",
      width: 96,
      render: (url: string | null) =>
        url ? (
          <img src={backendUrl(url)} alt="" loading="lazy" style={{ width: 80, height: 45, objectFit: "cover", borderRadius: 4 }} />
        ) : (
          <div style={{ width: 80, height: 45, background: "rgba(0,0,0,0.06)", borderRadius: 4 }} />
        ),
    },
    { title: "Time", dataIndex: "occurred_at", width: 170, render: fmtTime },
    { title: "Line", dataIndex: "line_code", width: 90, render: (c: string) => lineName(c) },
    { title: "Train", dataIndex: "train_no", width: 80 },
    { title: "Track", dataIndex: "track", width: 70, render: (v) => v ?? "—" },
    { title: "Section", dataIndex: "fault_section", render: (v) => v ?? "—" },
    { title: "Fault", dataIndex: "fault_type", render: (v) => v ?? "—" },
    {
      title: "Value",
      key: "value",
      width: 100,
      render: (_, a) => fmtNum(a.fault_value, a.fault_unit),
    },
    { title: "Grade", dataIndex: "grade", width: 70, render: (v) => (v ? <Tag>{v}</Tag> : "—") },
    {
      title: "Status",
      dataIndex: "verification_status",
      width: 110,
      render: (s: string) => <Tag color={STATUS_COLORS[s] ?? "blue"}>{s}</Tag>,
    },
    {
      title: "Media",
      dataIndex: "media_complete",
      width: 90,
      render: (ok: boolean) => (ok ? <Tag color="green">complete</Tag> : <Tag color="orange">partial</Tag>),
    },
  ];

  return (
    <PageContainer
      title="OPMS Alarms"
      subTitle="From the OACS backend"
      extra={
        <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
          Refresh
        </Button>
      }
    >
      <Card size="small" style={{ marginBottom: 16 }}>
        <Space wrap>
          <Select
            mode="multiple"
            allowClear
            placeholder="Line"
            style={{ minWidth: 140 }}
            options={(filterOptions?.lines ?? []).map((l) => ({ value: l.code, label: l.name }))}
            value={filters.line}
            onChange={(v) => set("line", v)}
          />
          <Select
            mode="multiple"
            allowClear
            placeholder="Train"
            style={{ minWidth: 140 }}
            options={trainOptions}
            value={filters.train}
            onChange={(v) => set("train", v)}
          />
          <DatePicker.RangePicker
            value={range}
            onChange={(v) => setRange(v)}
            minDate={filterOptions?.earliest ? dayjs(filterOptions.earliest) : undefined}
            maxDate={filterOptions?.latest ? dayjs(filterOptions.latest) : undefined}
          />
          <Select
            mode="multiple"
            allowClear
            placeholder="Track"
            style={{ minWidth: 110 }}
            options={options(filterOptions?.tracks ?? [])}
            value={filters.track}
            onChange={(v) => set("track", v)}
          />
          <Select
            mode="multiple"
            allowClear
            placeholder="Fault type"
            style={{ minWidth: 150 }}
            options={options(filterOptions?.fault_types ?? [])}
            value={filters.fault_type}
            onChange={(v) => set("fault_type", v)}
          />
          <Select
            mode="multiple"
            allowClear
            placeholder="Section"
            style={{ minWidth: 150 }}
            options={options(filterOptions?.fault_sections ?? [])}
            value={filters.fault_section}
            onChange={(v) => set("fault_section", v)}
          />
          <Select
            mode="multiple"
            allowClear
            placeholder="Grade"
            style={{ minWidth: 110 }}
            options={options(filterOptions?.grades ?? [])}
            value={filters.grade}
            onChange={(v) => set("grade", v)}
          />
          <Select
            mode="multiple"
            allowClear
            placeholder="Context"
            style={{ minWidth: 130 }}
            options={options(filterOptions?.context_labels ?? [])}
            value={filters.context_label}
            onChange={(v) => set("context_label", v)}
          />
          <Select
            mode="multiple"
            allowClear
            placeholder="Status"
            style={{ minWidth: 130 }}
            options={options(filterOptions?.verification_statuses ?? [])}
            value={filters.status}
            onChange={(v) => set("status", v)}
          />
          <Select
            allowClear
            placeholder="Media"
            style={{ minWidth: 120 }}
            options={[
              { value: "true", label: "Complete" },
              { value: "false", label: "Partial" },
            ]}
            value={filters.media_complete === undefined ? undefined : String(filters.media_complete)}
            onChange={(v?: string) => set("media_complete", v === undefined ? undefined : v === "true")}
          />
        </Space>
      </Card>

      {error && (
        <Alert type="error" showIcon message="Could not load alarms" description={error} style={{ marginBottom: 16 }} />
      )}

      <Card size="small" styles={{ body: { padding: 0 } }}>
        <Table<AlarmSummary>
          rowKey="id"
          size="small"
          columns={columns}
          dataSource={items}
          loading={loading && items.length === 0}
          pagination={false}
          locale={{ emptyText: <Empty description="No alarms" /> }}
          onRow={(a) => ({ onClick: () => setOpenId(a.id), style: { cursor: "pointer" } })}
          footer={() => (
            <Space style={{ width: "100%", justifyContent: "space-between" }}>
              <Typography.Text type="secondary">
                {items.length} alarm{items.length === 1 ? "" : "s"} shown
              </Typography.Text>
              {nextCursor && (
                <Button onClick={() => void load(nextCursor)} loading={loading}>
                  Load more
                </Button>
              )}
            </Space>
          )}
        />
      </Card>

      <AlarmDrawer id={openId} onClose={() => setOpenId(null)} lineName={lineName} />
    </PageContainer>
  );
}

function AlarmDrawer({
  id,
  onClose,
  lineName,
}: {
  id: string | null;
  onClose: () => void;
  lineName: (code: string) => string;
}) {
  const [alarm, setAlarm] = useState<AlarmDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    let live = true;
    setAlarm(null);
    setError(null);
    fetchAlarm(id).then(
      (a) => live && setAlarm(a),
      (err) => live && setError(errorText(err)),
    );
    return () => {
      live = false;
    };
  }, [id]);

  const videos = alarm?.media.filter((m) => m.kind === "video") ?? [];
  const images = alarm?.media.filter((m) => m.kind === "image") ?? [];
  const mediaLabel = (m: AlarmDetail["media"][number]) => `${m.camera} · ${m.spectrum} · ${m.variant}`;

  return (
    <Drawer open={!!id} onClose={onClose} width={720} title={alarm ? `Alarm ${alarm.source_alarm_id}` : "Alarm"}>
      {error && <Alert type="error" showIcon message="Could not load the alarm" description={error} />}
      {!alarm && !error && <Spin style={{ display: "block", marginTop: 48 }} />}
      {alarm && (
        <Space direction="vertical" size="large" style={{ width: "100%" }}>
          <Descriptions size="small" column={2} bordered>
            <Descriptions.Item label="Time">{fmtTime(alarm.occurred_at)}</Descriptions.Item>
            <Descriptions.Item label="Operating day">{alarm.operating_day}</Descriptions.Item>
            <Descriptions.Item label="Line">{lineName(alarm.line_code)}</Descriptions.Item>
            <Descriptions.Item label="Train">{alarm.train_no}</Descriptions.Item>
            <Descriptions.Item label="Track">{alarm.track ?? "—"}</Descriptions.Item>
            <Descriptions.Item label="Section">{alarm.fault_section ?? "—"}</Descriptions.Item>
            <Descriptions.Item label="Distance from last station">
              {fmtNum(alarm.distance_from_last_station)}
            </Descriptions.Item>
            <Descriptions.Item label="Speed">{fmtNum(alarm.speed)}</Descriptions.Item>
            <Descriptions.Item label="Fault type">{alarm.fault_type ?? "—"}</Descriptions.Item>
            <Descriptions.Item label="Fault item">{alarm.fault_item ?? "—"}</Descriptions.Item>
            <Descriptions.Item label="Value">{fmtNum(alarm.fault_value, alarm.fault_unit)}</Descriptions.Item>
            <Descriptions.Item label="Grade">{alarm.grade ?? "—"}</Descriptions.Item>
            <Descriptions.Item label="Context">{alarm.context_label ?? "—"}</Descriptions.Item>
            <Descriptions.Item label="OPMS state">{alarm.opms_state ?? "—"}</Descriptions.Item>
            <Descriptions.Item label="Status">
              <Tag color={STATUS_COLORS[alarm.verification_status] ?? "blue"}>{alarm.verification_status}</Tag>
            </Descriptions.Item>
            <Descriptions.Item label="Source">{alarm.source}</Descriptions.Item>
          </Descriptions>

          {alarm.media.length === 0 && <Empty description="No media for this alarm" />}

          {videos.map((m) => (
            <div key={m.id}>
              <Typography.Text type="secondary">{mediaLabel(m)}</Typography.Text>
              <video src={backendUrl(m.url)} controls preload="metadata" style={{ width: "100%", borderRadius: 4, marginTop: 4 }} />
            </div>
          ))}

          {images.length > 0 && (
            <Image.PreviewGroup>
              <Space wrap>
                {images.map((m) => (
                  <div key={m.id}>
                    <Image src={backendUrl(m.url)} width={200} style={{ borderRadius: 4 }} />
                    <div>
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        {mediaLabel(m)}
                      </Typography.Text>
                    </div>
                  </div>
                ))}
              </Space>
            </Image.PreviewGroup>
          )}
        </Space>
      )}
    </Drawer>
  );
}
