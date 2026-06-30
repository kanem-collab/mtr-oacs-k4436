import {
  CheckCircleTwoTone,
  CloseCircleTwoTone,
  CommentOutlined,
  ExperimentOutlined,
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
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  fetchEvents,
  fetchVlmStatus,
  runVlm,
  type EventQuery,
  type EventView,
  type VlmStatus,
} from "../api";
import {
  CONTEXTS,
  HUMAN_LABELS,
  MODEL_LABELS,
  contextColor,
  humanLabelColor,
  modelArcText,
  modelLabelColor,
} from "../constants";

const { RangePicker } = DatePicker;

export function AlarmQueue() {
  const navigate = useNavigate();
  const { message } = App.useApp();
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
  const [vlm, setVlm] = useState<VlmStatus | null>(null);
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
          if (status.error) message.error(`VLM analysis failed: ${status.error}`);
          else message.success(`VLM analysis complete (${status.processed} events)`);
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

  const handleRunVlm = async () => {
    try {
      const res = await runVlm(false);
      if (!res.started) {
        message.info(res.message ?? "Nothing to analyze");
        return;
      }
      message.success(`Started VLM analysis on ${res.total} unverified event(s)`);
      setVlm({
        running: true,
        total: res.total,
        processed: 0,
        lastEvent: null,
        startedAt: new Date().toISOString(),
        finishedAt: null,
        error: null,
        modelState: "loading",
        modelError: null,
        pending: 0,
      });
      pollVlm();
    } catch (e) {
      message.error(`Could not start VLM analysis: ${(e as Error).message}`);
    }
  };

  const vlmRunning = vlm?.running ?? false;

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
      title: "Context",
      dataIndex: "context_label",
      key: "context_label",
      width: 150,
      render: (c: string) => <Tag color={contextColor(c)}>{c}</Tag>,
    },
    {
      title: "Media",
      key: "media",
      width: 130,
      render: (_, r) => (
        <Space size={4}>
          <Tooltip title="Left view">
            {r.assets.left_mp4.exists && !r.assets.left_mp4.is_zero_byte ? (
              <CheckCircleTwoTone twoToneColor="#52c41a" />
            ) : (
              <CloseCircleTwoTone twoToneColor="#ff4d4f" />
            )}
          </Tooltip>
          <Tooltip title="Right view">
            {r.assets.right_mp4.exists && !r.assets.right_mp4.is_zero_byte ? (
              <CheckCircleTwoTone twoToneColor="#52c41a" />
            ) : (
              <CloseCircleTwoTone twoToneColor="#ff4d4f" />
            )}
          </Tooltip>
          {r.media_complete ? (
            <Tag color="green">Complete</Tag>
          ) : (
            <Tag color="error">Incomplete</Tag>
          )}
        </Space>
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
      title: "Human label",
      dataIndex: "human_label",
      key: "human_label",
      width: 200,
      render: (l: string | null) =>
        l ? (
          <Tag color={humanLabelColor(l)}>{l}</Tag>
        ) : (
          <Typography.Text type="secondary">—</Typography.Text>
        ),
    },
    {
      title: "Arc? (VLM)",
      key: "model",
      width: 150,
      render: (_, r) => {
        const p = r.model_prediction;
        if (p.arc === null) {
          return <Typography.Text type="secondary">Not analyzed</Typography.Text>;
        }
        return (
          <Tooltip title={p.evidence ?? undefined}>
            <Space size={4}>
              <Tag color={modelLabelColor(p.label)}>{modelArcText(p.arc)}</Tag>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                {(p.confidence * 100).toFixed(0)}%
              </Typography.Text>
            </Space>
          </Tooltip>
        );
      },
    },
    {
      title: "Arc",
      key: "arc",
      width: 70,
      align: "center",
      render: (_, r) =>
        r.arc_segments.length > 0 ? (
          <Tooltip title={`${r.arc_segments.length} arc segment(s)`}>
            <Badge count={r.arc_segments.length} color="#1677ff">
              <ThunderboltFilled style={{ color: "#fa8c16", fontSize: 16 }} />
            </Badge>
          </Tooltip>
        ) : (
          <Typography.Text type="secondary">—</Typography.Text>
        ),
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
      content="Filter the OPMS event queue, then open an event to review synchronized media and capture verification labels."
      extra={[
        <Tooltip
          key="run-vlm"
          title="Run the MiniCPM-V arc detector on every unverified event with playable media"
        >
          <Button
            type="primary"
            icon={<ExperimentOutlined />}
            loading={vlmRunning}
            onClick={handleRunVlm}
          >
            {vlmRunning ? "Analyzing…" : "Run VLM on unverified"}
          </Button>
        </Tooltip>,
      ]}
    >
      {vlm && (vlmRunning || vlm.finishedAt) && (
        <Card size="small" style={{ marginBottom: 16 }}>
          <Space direction="vertical" style={{ width: "100%" }} size={4}>
            <Space>
              <ExperimentOutlined style={{ color: "#1677ff" }} />
              <Typography.Text strong>
                {vlmRunning ? "VLM arc analysis running" : "Last VLM analysis"}
              </Typography.Text>
              <Typography.Text type="secondary">
                {vlm.processed}/{vlm.total} events
                {vlm.lastEvent ? ` · latest ${vlm.lastEvent}` : ""}
              </Typography.Text>
              {vlmRunning && vlm.modelState === "loading" && (
                <Tag color="processing">loading model…</Tag>
              )}
              {vlm.modelState === "ready" && (
                <Tag color="success">model resident</Tag>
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
          <Col xs={24} md={8} lg={6}>
            <Input.Search
              allowClear
              placeholder="Search event ID"
              onSearch={(v) => patch({ search: v })}
            />
          </Col>
          <Col xs={24} md={8} lg={5}>
            <Select
              mode="multiple"
              allowClear
              style={{ width: "100%" }}
              placeholder="Context"
              options={CONTEXTS.map((c) => ({ label: c, value: c }))}
              onChange={(v) => patch({ context: v })}
              maxTagCount="responsive"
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
              placeholder="Model prediction"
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

      <Card size="small" styles={{ body: { padding: 0 } }}>
        <Table<EventView>
          rowKey="event_id"
          columns={columns}
          dataSource={data}
          loading={loading}
          size="middle"
          scroll={{ x: 1180 }}
          onChange={onTableChange}
          onRow={(record) => ({
            onClick: () => navigate(`/verify/${record.event_id}`),
            style: { cursor: "pointer" },
          })}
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
