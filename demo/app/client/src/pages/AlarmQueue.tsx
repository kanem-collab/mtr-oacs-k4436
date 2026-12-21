import {
  CommentOutlined,
  DeleteOutlined,
  ExperimentOutlined,
  ExportOutlined,
  ReloadOutlined,
  ThunderboltFilled,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import {
  App,
  Badge,
  Button,
  Card,
  Col,
  DatePicker,
  Input,
  InputNumber,
  Popconfirm,
  Progress,
  Row,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Tooltip,
  Typography,
} from "antd";
import type { ColumnsType, TablePaginationConfig } from "antd/es/table/interface";
import dayjs from "dayjs";
import { useCallback, useEffect, useRef, useState, type Key, type MouseEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  CHAINAGE_NOTE,
  ChainageCell,
  StationCell,
  trackLabel,
} from "../components/AlarmLocation";
import {
  deleteEvent,
  fetchEvents,
  fetchVlmStatus,
  runEventEquipmentDetection,
  runEventSparkDetection,
  runEventVlm,
  type EventQuery,
  type EventView,
  type VlmStatus,
} from "../api";
import {
  formatQueueAiLabel,
  HUMAN_LABELS,
  MODEL_LABELS,
  NON_ALERT_AI_LABELS,
  sparkDetectionFor,
  sparkTierColor,
} from "../constants";
import {
  clampEquipmentConfThreshold,
  getSavedEquipmentConfThreshold,
  saveEquipmentConfThreshold,
} from "../settings";
import { LabelStudioProjectSelect } from "../components/LabelStudioProjectSelect";
import { useLabelStudioProjects } from "../hooks/useLabelStudioProjects";

const { RangePicker } = DatePicker;

interface BulkProgressState {
  kind: "vlm" | "equipment" | "spark";
  total: number;
  processed: number;
  ok: number;
  failed: number;
  currentId: string | null;
}

export function AlarmQueue() {
  const navigate = useNavigate();
  const { message } = App.useApp();
  const labelStudio = useLabelStudioProjects();
  const [data, setData] = useState<EventView[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [sort, setSort] = useState<{ field: string; order: string }>({
    field: "sort_key",
    order: "descend",
  });

  const [filters, setFilters] = useState<EventQuery>({});
  const [queueView, setQueueView] = useState<"all" | "non-alerts">("all");
  const [vlm, setVlm] = useState<VlmStatus | null>(null);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);
  const [bulkRunning, setBulkRunning] = useState<"vlm" | "equipment" | "spark" | "delete" | null>(
    null,
  );
  const [bulkProgress, setBulkProgress] = useState<BulkProgressState | null>(null);
  const [equipmentConfThreshold, setEquipmentConfThreshold] = useState(
    getSavedEquipmentConfThreshold,
  );
  const [savedEquipmentConfThreshold, setSavedEquipmentConfThreshold] = useState(
    getSavedEquipmentConfThreshold,
  );
  const pollRef = useRef<number | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    fetchEvents({
      ...filters,
      page,
      pageSize,
      sortField: sort.field,
      sortOrder: sort.order,
    })
      .then((res) => {
        setData(res.items);
        setTotal(res.total);
      })
      .finally(() => setLoading(false));
  }, [filters, page, pageSize, sort]);

  useEffect(() => {
    load();
  }, [load]);

  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const pollVlm = useCallback(() => {
    stopPolling();
    pollRef.current = window.setInterval(async () => {
      try {
        const status = await fetchVlmStatus();
        setVlm(status);
        if (!status.running) {
          stopPolling();
          load();
          if (status.error) message.error(`AI Validation (VLM) failed: ${status.error}`);
          else message.success(`AI Validation (VLM) complete (${status.processed} events)`);
        }
      } catch {
        /* keep polling */
      }
    }, 1500);
  }, [load, message, stopPolling]);

  // Resume polling if an analysis is already running (e.g. after a refresh).
  useEffect(() => {
    fetchVlmStatus()
      .then((status) => {
        setVlm(status);
        if (status.running) pollVlm();
      })
      .catch(() => {});
    return stopPolling;
  }, [pollVlm, stopPolling]);

  const vlmRunning = vlm?.running ?? false;
  const selectedEventIds = selectedRowKeys.map(String);
  const bulkProgressPercent = bulkProgress?.total
    ? Math.round((bulkProgress.processed / bulkProgress.total) * 100)
    : 0;
  const equipmentConfDirty =
    Math.round(equipmentConfThreshold * 100) !== Math.round(savedEquipmentConfThreshold * 100);

  const replaceEvent = (updated: EventView) => {
    setData((rows) => rows.map((row) => (row.event_id === updated.event_id ? updated : row)));
  };

  const removeEventsFromTable = (ids: string[]) => {
    const idSet = new Set(ids);
    setData((rows) => rows.filter((row) => !idSet.has(row.event_id)));
    setTotal((value) => Math.max(0, value - idSet.size));
    setSelectedRowKeys((keys) => keys.filter((key) => !idSet.has(String(key))));
  };

  const runSelectedSparkDetection = async () => {
    if (!selectedEventIds.length) return;
    const ids = selectedEventIds;
    setBulkRunning("spark");
    setBulkProgress({
      kind: "spark",
      total: ids.length,
      processed: 0,
      ok: 0,
      failed: 0,
      currentId: null,
    });
    let ok = 0;
    let failed = 0;
    try {
      for (const id of ids) {
        setBulkProgress((prev) => (prev ? { ...prev, currentId: id } : prev));
        try {
          replaceEvent(await runEventSparkDetection(id));
          ok += 1;
        } catch {
          failed += 1;
        }
        setBulkProgress((prev) =>
          prev
            ? {
                ...prev,
                processed: ok + failed,
                ok,
                failed,
                currentId: ok + failed >= ids.length ? null : prev.currentId,
              }
            : prev,
        );
      }
      if (failed) {
        message.warning(`AI detection finished: ${ok} updated, ${failed} failed`);
      } else {
        message.success(`AI detection finished for ${ok} selected event(s)`);
      }
      setSelectedRowKeys([]);
    } finally {
      setBulkRunning(null);
      setBulkProgress(null);
    }
  };

  const runSelectedVlm = async () => {
    if (!selectedEventIds.length) return;
    const ids = selectedEventIds;
    setBulkRunning("vlm");
    setBulkProgress({
      kind: "vlm",
      total: ids.length,
      processed: 0,
      ok: 0,
      failed: 0,
      currentId: null,
    });
    let ok = 0;
    let failed = 0;
    try {
      for (const id of ids) {
        setBulkProgress((prev) => (prev ? { ...prev, currentId: id } : prev));
        try {
          replaceEvent(await runEventVlm(id));
          ok += 1;
        } catch {
          failed += 1;
        }
        setBulkProgress((prev) =>
          prev
            ? {
                ...prev,
                processed: ok + failed,
                ok,
                failed,
                currentId: ok + failed >= ids.length ? null : prev.currentId,
              }
            : prev,
        );
      }
      if (failed) {
        message.warning(`AI Validation (VLM) finished: ${ok} updated, ${failed} failed`);
      } else {
        message.success(`AI Validation (VLM) finished for ${ok} selected event(s)`);
      }
      setSelectedRowKeys([]);
    } finally {
      setBulkRunning(null);
      setBulkProgress(null);
    }
  };

  const runSelectedEquipmentDetection = async () => {
    if (!selectedEventIds.length) return;
    const ids = selectedEventIds;
    setBulkRunning("equipment");
    setBulkProgress({
      kind: "equipment",
      total: ids.length,
      processed: 0,
      ok: 0,
      failed: 0,
      currentId: null,
    });
    let ok = 0;
    let failed = 0;
    try {
      for (const id of ids) {
        setBulkProgress((prev) => (prev ? { ...prev, currentId: id } : prev));
        try {
          replaceEvent(await runEventEquipmentDetection(id, equipmentConfThreshold));
          ok += 1;
        } catch {
          failed += 1;
        }
        setBulkProgress((prev) =>
          prev
            ? {
                ...prev,
                processed: ok + failed,
                ok,
                failed,
                currentId: ok + failed >= ids.length ? null : prev.currentId,
              }
            : prev,
        );
      }
      const pct = Math.round(equipmentConfThreshold * 100);
      if (failed) {
        message.warning(`OHL detection @ ${pct}% finished: ${ok} updated, ${failed} failed`);
      } else {
        message.success(`OHL detection @ ${pct}% finished for ${ok} selected event(s)`);
      }
      setSelectedRowKeys([]);
    } finally {
      setBulkRunning(null);
    }
  };

  const deleteEvents = async (ids: string[]) => {
    if (!ids.length) return;
    setBulkRunning("delete");
    let ok = 0;
    let failed = 0;
    const deletedIds: string[] = [];
    try {
      for (const id of ids) {
        try {
          await deleteEvent(id);
          ok += 1;
          deletedIds.push(id);
        } catch {
          failed += 1;
        }
      }
      if (deletedIds.length) removeEventsFromTable(deletedIds);
      if (failed) {
        message.warning(`Deleted ${ok} event(s), ${failed} failed`);
      } else {
        message.success(`Deleted ${ok} event(s)`);
      }
      load();
    } finally {
      setBulkRunning(null);
    }
  };

  const saveEquipmentConfidence = () => {
    const saved = saveEquipmentConfThreshold(equipmentConfThreshold);
    setEquipmentConfThreshold(saved);
    setSavedEquipmentConfThreshold(saved);
    message.success(`Saved OHL confidence at ${Math.round(saved * 100)}%`);
  };

  const renderOhlStatus = (event: EventView) => {
    const detection = event.equipment_detection;
    if (detection.status === "not_analyzed") {
      return <Tag>Not run</Tag>;
    }

    if (detection.status === "error") {
      return (
        <Tooltip title={detection.error ?? "OHL detection failed"}>
          <Tag color="error">Error</Tag>
        </Tooltip>
      );
    }

    const maxConfidence =
      Math.max(
        detection.summary.max_confidence,
        detection.summary.max_neutral_confidence ?? 0,
      ) * 100;
    const threshold =
      detection.confidence_threshold == null
        ? null
        : Math.round(detection.confidence_threshold * 100);
    const tooltip = [
      `${detection.summary.segment_count} segment(s)`,
      `${detection.summary.box_count + (detection.summary.neutral_box_count ?? 0)} box(es)`,
      `max ${maxConfidence.toFixed(0)}%`,
      threshold == null ? null : `threshold ${threshold}%`,
    ]
      .filter(Boolean)
      .join(" · ");

    const classNames = [
      ...new Set(
        [detection.sides.left, detection.sides.right].flatMap((side) =>
          (side?.segments ?? []).map((seg) => seg.class_name).filter(Boolean),
        ),
      ),
    ];
    const label = classNames.length
      ? classNames.join(" · ")
      : detection.summary.detected
        ? "Detected"
        : "No OHL";

    return (
      <Tooltip title={tooltip}>
        <Space size={4}>
          <Tag color={detection.summary.detected ? "green" : "default"}>{label}</Tag>
          {detection.summary.segment_count > 0 && (
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              {detection.summary.segment_count}
            </Typography.Text>
          )}
        </Space>
      </Tooltip>
    );
  };

  const patch = (p: Partial<EventQuery>) => {
    setPage(1);
    setFilters((f) => ({ ...f, ...p }));
  };

  const columns: ColumnsType<EventView> = [
    {
      title: "Event ID",
      dataIndex: "event_id",
      key: "event_id",
      sorter: true,
      width: 110,
      render: (id: string) => <Typography.Text strong>{id}</Typography.Text>,
    },
    {
      title: "Date",
      dataIndex: "event_date",
      key: "event_date",
      sorter: true,
      width: 120,
      render: (d: string | null) => d ?? <Typography.Text type="secondary">—</Typography.Text>,
    },
    {
      title: "Station",
      key: "station",
      width: 190,
      render: (_, r) => <StationCell loc={r.location} />,
    },
    {
      title: (
        <Tooltip title={CHAINAGE_NOTE}>
          <span>Chainage (km)</span>
        </Tooltip>
      ),
      key: "chainage",
      width: 120,
      render: (_, r) => <ChainageCell loc={r.location} />,
    },
    {
      title: "Track",
      key: "track",
      width: 80,
      render: (_, r) =>
        trackLabel(r.location?.track_direction) ?? (
          <Typography.Text type="secondary">—</Typography.Text>
        ),
    },
    {
      title: "Speed",
      key: "speed",
      width: 95,
      render: (_, r) =>
        r.location?.speed_kmh != null ? (
          `${r.location.speed_kmh} km/h`
        ) : (
          <Typography.Text type="secondary">—</Typography.Text>
        ),
    },
    {
      title: "Status",
      dataIndex: "verification_status",
      key: "verification_status",
      width: 110,
      render: (s: string) =>
        s === "verified" ? (
          <Badge status="success" text="Verified" />
        ) : (
          <Badge status="default" text="Unverified" />
        ),
    },
    {
      title: "Confidence",
      key: "confidence",
      width: 100,
      sorter: true,
      render: (_, r) => {
        const spark = sparkDetectionFor(r);
        if (spark.status === "not_analyzed") {
          return <Typography.Text type="secondary">—</Typography.Text>;
        }
        const conf =
          spark.summary.peak_tier_conf != null
            ? spark.summary.peak_tier_conf
            : spark.summary.max_spark_conf;
        if (!spark.summary.detected && spark.status === "analyzed") {
          return <Typography.Text type="secondary">—</Typography.Text>;
        }
        return <Typography.Text>{(conf * 100).toFixed(0)}%</Typography.Text>;
      },
    },
    {
      title: "AI label",
      key: "ai_label",
      width: 220,
      render: (_, r) => {
        const spark = sparkDetectionFor(r);
        const label = formatQueueAiLabel(r);
        if (spark.status === "error") {
          return (
            <Tooltip title={spark.error ?? "Spark detection failed"}>
              <Tag color="error">{label}</Tag>
            </Tooltip>
          );
        }
        const tierTag = spark.summary.peak_tier ?? label;
        return (
          <Tooltip title={label}>
            <Tag color={sparkTierColor(tierTag)}>{label}</Tag>
          </Tooltip>
        );
      },
    },
    {
      title: "OHL label",
      key: "ohl",
      width: 180,
      render: (_, r) => renderOhlStatus(r),
    },
    {
      title: "Notes",
      key: "comments",
      width: 70,
      align: "center",
      render: (_, r) =>
        r.comments.length > 0 ? (
          <Badge count={r.comments.length} size="small">
            <CommentOutlined />
          </Badge>
        ) : (
          <Typography.Text type="secondary">—</Typography.Text>
        ),
    },
    {
      title: "Actions",
      key: "actions",
      width: 180,
      align: "center",
      render: (_, r) => (
        <Space size={4} onClick={(event) => event.stopPropagation()}>
          <Button size="small" onClick={() => navigate(`/verify/${r.event_id}`)}>
            Review detection
          </Button>
        <Popconfirm
          title="Delete event from queue?"
          description={`Remove event ${r.event_id} and its saved labels/detections.`}
          okText="Delete"
          okButtonProps={{ danger: true }}
          onConfirm={(event) => {
            event?.stopPropagation();
            void deleteEvents([r.event_id]);
          }}
          onCancel={(event) => event?.stopPropagation()}
        >
          <Button
            danger
            type="text"
            icon={<DeleteOutlined />}
            loading={bulkRunning === "delete"}
            onClick={(event: MouseEvent<HTMLElement>) => event.stopPropagation()}
          />
        </Popconfirm>
        </Space>
      ),
    },
  ];

  const onTableChange = (
    pagination: TablePaginationConfig,
    _f: unknown,
    sorter: any,
  ) => {
    setPage(pagination.current ?? 1);
    setPageSize(pagination.pageSize ?? 20);
    if (sorter?.field) {
      setSort({ field: sorter.field, order: sorter.order ?? "descend" });
    }
  };

  return (
    <PageContainer
      header={{
        title: "Alarm Queue",
        breadcrumb: { items: [{ title: "OACS" }, { title: "Alarm Queue" }] },
      }}
      content="A flash away from the pantograph–contact-wire contact point is a false alarm. Use Review detection to open an event."
      extra={[
        <Space key="queue-actions" direction="vertical" align="end" size={6}>
          <div style={{ width: 280 }}>
            <LabelStudioProjectSelect
              size="small"
              showOpenLink={false}
              value={labelStudio.projectId}
              onChange={labelStudio.setProjectId}
            />
          </div>
          <Space wrap>
            <Popconfirm
              title="Delete selected events?"
              description={`Remove ${selectedRowKeys.length} selected event(s) and their saved labels/detections.`}
              okText="Delete"
              okButtonProps={{ danger: true }}
              disabled={!selectedRowKeys.length || !!bulkRunning}
              onConfirm={() => void deleteEvents(selectedEventIds)}
            >
              <Button
                danger
                icon={<DeleteOutlined />}
                disabled={!selectedRowKeys.length || !!bulkRunning}
                loading={bulkRunning === "delete"}
              >
                Delete selected
              </Button>
            </Popconfirm>
            <Tooltip title="Run spark dual-head detection (primary alarm AI)">
              <Button
                icon={<ThunderboltFilled />}
                disabled={!selectedRowKeys.length || !!bulkRunning}
                loading={bulkRunning === "spark"}
                onClick={runSelectedSparkDetection}
              >
                Run AI detection
              </Button>
            </Tooltip>
            <Tooltip title="Optional MiniCPM validator — does not set queue tier">
              <Button
                icon={<ExperimentOutlined />}
                disabled={!selectedRowKeys.length || !!bulkRunning || vlmRunning}
                loading={bulkRunning === "vlm"}
                onClick={runSelectedVlm}
              >
                AI Validation (VLM)
              </Button>
            </Tooltip>
          </Space>
          <Space size={8}>
            <Typography.Text type="secondary" style={{ fontSize: 12 }}>
              OHL confidence
            </Typography.Text>
            <InputNumber
              min={1}
              max={99}
              step={5}
              value={Math.round(equipmentConfThreshold * 100)}
              formatter={(value) => `${value}%`}
              parser={(value) => Number(value?.replace("%", "") ?? 35)}
              disabled={!!bulkRunning}
              onChange={(value) => {
                if (typeof value === "number" && Number.isFinite(value)) {
                  setEquipmentConfThreshold(clampEquipmentConfThreshold(value / 100));
                }
              }}
              style={{ width: 86 }}
            />
            <Button
              disabled={!equipmentConfDirty || !!bulkRunning}
              onClick={saveEquipmentConfidence}
            >
              Save
            </Button>
          </Space>
          <Button
            icon={<ExportOutlined />}
            href="http://192.168.50.214:8081/projects/4/data"
            target="_blank"
            rel="noreferrer"
          >
            Label Studio
          </Button>
        </Space>,
      ]}
    >
      {bulkProgress && (
        <Card size="small" style={{ marginBottom: 16 }}>
          <Space direction="vertical" style={{ width: "100%" }} size={4}>
            <Space wrap>
              {bulkProgress.kind === "vlm" ? (
                <ExperimentOutlined style={{ color: "#1677ff" }} />
              ) : bulkProgress.kind === "spark" ? (
                <ThunderboltFilled style={{ color: "#fa541c" }} />
              ) : (
                <ThunderboltFilled style={{ color: "#fa8c16" }} />
              )}
              <Typography.Text strong>
                {bulkProgress.kind === "vlm"
                  ? "AI Validation (VLM)"
                  : bulkProgress.kind === "spark"
                    ? "AI detection (spark dual-head)"
                    : "OHL equipment detection"}
                {bulkRunning === bulkProgress.kind ? " running" : " complete"}
              </Typography.Text>
              <Typography.Text type="secondary">
                {bulkProgress.processed}/{bulkProgress.total} events
                {bulkProgress.currentId ? ` · current ${bulkProgress.currentId}` : ""}
              </Typography.Text>
              <Tag color="success">{bulkProgress.ok} updated</Tag>
              {bulkProgress.failed > 0 && <Tag color="error">{bulkProgress.failed} failed</Tag>}
            </Space>
            <Progress
              percent={bulkProgressPercent}
              status={
                bulkProgress.failed > 0
                  ? "exception"
                  : bulkRunning === bulkProgress.kind
                    ? "active"
                    : "success"
              }
              size="small"
            />
          </Space>
        </Card>
      )}

      {vlm && (vlmRunning || vlm.finishedAt) && (
        <Card size="small" style={{ marginBottom: 16 }}>
          <Space direction="vertical" style={{ width: "100%" }} size={4}>
            <Space>
              <ExperimentOutlined style={{ color: "#1677ff" }} />
              <Typography.Text strong>
                {vlmRunning ? "AI Validation (VLM) running" : "Last AI Validation (VLM)"}
              </Typography.Text>
              <Typography.Text type="secondary">
                {vlm.processed}/{vlm.total} events
                {vlm.lastEvent ? ` · latest ${vlm.lastEvent}` : ""}
              </Typography.Text>
              {vlmRunning && vlm.modelState === "loading" && (
                <Tag color="processing">loading model…</Tag>
              )}
              {vlm.modelState === "ready" && (
                <Tag color="success">AI engine ready</Tag>
              )}
            </Space>
            <Progress
              percent={vlm.total ? Math.round((vlm.processed / vlm.total) * 100) : 0}
              status={vlm.error ? "exception" : vlmRunning ? "active" : "success"}
              size="small"
            />
            {vlm.error && (
              <Typography.Text type="danger" style={{ fontSize: 12 }}>
                {vlm.error}
              </Typography.Text>
            )}
          </Space>
        </Card>
      )}

      <Card size="small" style={{ marginBottom: 16 }}>
        <Row gutter={[12, 12]}>
          <Col xs={24} md={8} lg={5}>
            <Select
              style={{ width: "100%" }}
              value={queueView}
              options={[
                { label: "All events", value: "all" },
                { label: "Non-alerts", value: "non-alerts" },
              ]}
              onChange={(value: "all" | "non-alerts") => {
                setQueueView(value);
                patch({
                  prediction: value === "non-alerts" ? [...NON_ALERT_AI_LABELS] : undefined,
                });
              }}
            />
          </Col>
          <Col xs={24} md={8} lg={6}>
            <Input.Search
              allowClear
              placeholder="Search event ID"
              onSearch={(v) => patch({ search: v })}
            />
          </Col>
          <Col xs={12} md={8} lg={4}>
            <Select
              allowClear
              style={{ width: "100%" }}
              placeholder="Status"
              options={[
                { label: "Verified", value: "verified" },
                { label: "Unverified", value: "unverified" },
              ]}
              onChange={(v) => patch({ status: v })}
            />
          </Col>
          <Col xs={12} md={8} lg={4}>
            <Select
              allowClear
              style={{ width: "100%" }}
              placeholder="Media completeness"
              options={[
                { label: "Complete", value: "complete" },
                { label: "Incomplete", value: "incomplete" },
              ]}
              onChange={(v) => patch({ completeness: v })}
            />
          </Col>
          <Col xs={12} md={8} lg={4}>
            <Select
              allowClear
              style={{ width: "100%" }}
              placeholder="OHL"
              options={[
                { label: "Not run", value: "not_analyzed" },
                { label: "Detected", value: "detected" },
                { label: "No OHL", value: "none" },
                { label: "Error", value: "error" },
              ]}
              onChange={(v) => patch({ ohl: v })}
            />
          </Col>
          <Col xs={24} md={8} lg={5}>
            <RangePicker
              style={{ width: "100%" }}
              onChange={(vals) =>
                patch({
                  dateFrom: vals?.[0] ? dayjs(vals[0]).format("YYYY-MM-DD") : undefined,
                  dateTo: vals?.[1] ? dayjs(vals[1]).format("YYYY-MM-DD") : undefined,
                })
              }
            />
          </Col>
          <Col xs={24} md={12} lg={7}>
            <Select
              mode="multiple"
              allowClear
              style={{ width: "100%" }}
              placeholder="AI label (spark)"
              options={MODEL_LABELS.map((c) => ({ label: c, value: c }))}
              onChange={(v) => patch({ prediction: v })}
              maxTagCount="responsive"
            />
          </Col>
          <Col xs={24} md={12} lg={7}>
            <Select
              mode="multiple"
              allowClear
              style={{ width: "100%" }}
              placeholder="Human label"
              options={HUMAN_LABELS.map((c) => ({ label: c, value: c }))}
              onChange={(v) => patch({ human_label: v })}
              maxTagCount="responsive"
            />
          </Col>
          <Col xs={24} md={12} lg={6}>
            <Space>
              <Switch
                checkedChildren="Has arc"
                unCheckedChildren="Has arc"
                onChange={(v) => patch({ hasArc: v })}
              />
              <Button icon={<ReloadOutlined />} onClick={load}>
                Refresh
              </Button>
            </Space>
          </Col>
        </Row>
      </Card>

      <Typography.Paragraph type="secondary" style={{ margin: "0 0 8px" }}>
        {CHAINAGE_NOTE}
      </Typography.Paragraph>

      <Card size="small" styles={{ body: { padding: 0 } }}>
        <Table<EventView>
          rowKey="event_id"
          rowSelection={{
            selectedRowKeys,
            preserveSelectedRowKeys: true,
            onChange: setSelectedRowKeys,
          }}
          columns={columns}
          dataSource={data}
          loading={loading}
          size="middle"
          scroll={{ x: 1565 }}
          onChange={onTableChange}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (t) => `${t.toLocaleString()} events`,
            pageSizeOptions: [10, 20, 50, 100],
          }}
        />
      </Card>
    </PageContainer>
  );
}
