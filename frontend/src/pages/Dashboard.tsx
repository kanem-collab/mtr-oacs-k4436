import {
  AlertOutlined,
  ArrowRightOutlined,
  CalendarOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  DatabaseOutlined,
  FileImageOutlined,
  RightOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import {
  Alert,
  Button,
  Card,
  Col,
  Empty,
  List,
  Progress,
  Row,
  Space,
  Tag,
  Typography,
} from "antd";
import dayjs from "dayjs";
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  fetchAlarmFilters,
  fetchAlarms,
  type AlarmQuery,
  type AlarmSummary,
} from "../api";
import { UploadDemoMediaModal } from "../components/UploadDemoMediaModal";
import { useCan } from "../me";
import { StatCard } from "../components/StatCard";

const GRADES = [
  { grade: "1", label: "Grade 1", color: "#cf1322" },
  { grade: "2", label: "Grade 2", color: "#fa8c16" },
  { grade: "3", label: "Grade 3", color: "#fadb14" },
] as const;

interface Overview {
  total: number;
  unverified: number;
  verified: number;
  mediaComplete: number;
  byGrade: Record<string, number>;
  latest: string | null;
  latestAlarms: AlarmSummary[];
}

/** How many alarms match, without fetching them. */
const count = (q: AlarmQuery) =>
  fetchAlarms({ ...q, limit: 1 }).then((page) => page.total);

async function loadOverview(): Promise<Overview> {
  const [
    total,
    unverified,
    verified,
    mediaComplete,
    filters,
    latest,
    ...grades
  ] = await Promise.all([
    count({}),
    count({ status: ["unverified"] }),
    count({ status: ["verified"] }),
    count({ media_complete: true }),
    fetchAlarmFilters(),
    fetchAlarms({ limit: 3 }),
    ...GRADES.map((g) => count({ status: ["unverified"], grade: [g.grade] })),
  ]);
  return {
    total,
    unverified,
    verified,
    mediaComplete,
    byGrade: Object.fromEntries(GRADES.map((g, i) => [g.grade, grades[i]])),
    latest: filters.latest,
    latestAlarms: latest.items,
  };
}

/** The alarm's grade in its colour from the breakdown; nothing for alarms OPMS does not grade. */
function GradeTag({ grade }: { grade: string | null }) {
  const tag = { "1": "red", "2": "orange", "3": "gold" }[grade ?? ""];
  if (!tag) return null;
  return (
    <Tag color={tag} bordered={false} style={{ marginInlineEnd: 0 }}>
      Grade {grade}
    </Tag>
  );
}

const pct = (part: number, whole: number) =>
  Math.round((part / Math.max(1, whole)) * 100);

export function Dashboard() {
  const [data, setData] = useState<Overview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const canImport = useCan("data.import");
  const navigate = useNavigate();

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    loadOverview()
      .then(setData)
      .catch((e: unknown) =>
        setError(e instanceof Error ? e.message : String(e)),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(load, [load]);

  const value = (n: number | undefined) =>
    loading ? "" : (n ?? 0).toLocaleString();
  const ungraded = data
    ? data.unverified -
      GRADES.reduce((sum, g) => sum + (data.byGrade[g.grade] ?? 0), 0)
    : 0;

  return (
    <PageContainer
      header={{
        title: "Dashboard",
        breadcrumb: { items: [{ title: "OACS" }, { title: "Dashboard" }] },
        extra: canImport && [
          <Button
            key="upload"
            type="primary"
            icon={<UploadOutlined />}
            onClick={() => setUploadOpen(true)}
          >
            Upload demo media
          </Button>,
        ],
      }}
      content="A snapshot of the alarms collected from OPMS and how many have been reviewed."
    >
      {error && (
        <Alert
          type="error"
          showIcon
          message="The dashboard could not load the alarms"
          description={error}
          action={<Button onClick={load}>Try again</Button>}
          style={{ marginBottom: 16 }}
        />
      )}

      <div className="dash-stats">
        <Row gutter={[16, 16]}>
          <Col xs={24} md={8}>
            <StatCard
              label="Total alarms"
              value={value(data?.total)}
              loading={loading}
              icon={<DatabaseOutlined />}
            />
          </Col>
          <Col xs={24} md={8}>
            <StatCard
              label="Awaiting review"
              value={value(data?.unverified)}
              suffix={data ? `${pct(data.unverified, data.total)}%` : undefined}
              loading={loading}
              accent="#1677FF"
              icon={<ClockCircleOutlined />}
            />
          </Col>
          <Col xs={24} md={8}>
            <StatCard
              label="Verified"
              value={value(data?.verified)}
              suffix={data ? `${pct(data.verified, data.total)}%` : undefined}
              loading={loading}
              accent="#52C41A"
              icon={<CheckCircleOutlined />}
            />
          </Col>
        </Row>

        <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
          <Col xs={24} md={8}>
            <StatCard
              label="Grade 1 awaiting review"
              value={value(data?.byGrade["1"])}
              loading={loading}
              accent={data?.byGrade["1"] ? "#CF1322" : undefined}
              icon={<AlertOutlined />}
            />
          </Col>
          <Col xs={24} md={8}>
            <StatCard
              label="With all files"
              value={value(data?.mediaComplete)}
              suffix={
                data ? `${pct(data.mediaComplete, data.total)}%` : undefined
              }
              loading={loading}
              icon={<FileImageOutlined />}
            />
          </Col>
          <Col xs={24} md={8}>
            <StatCard
              label="Latest alarm"
              value={
                loading
                  ? ""
                  : data?.latest
                    ? dayjs(data.latest).format("D MMM")
                    : "None"
              }
              loading={loading}
              icon={<CalendarOutlined />}
            />
          </Col>
        </Row>
      </div>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={10}>
          <Card
            title="Awaiting review by grade"
            loading={loading}
            style={{ height: "100%" }}
          >
            {data && data.unverified === 0 ? (
              <Typography.Text type="secondary">
                Every alarm has been reviewed.
              </Typography.Text>
            ) : (
              <Space direction="vertical" size={12} style={{ width: "100%" }}>
                {[
                  ...GRADES,
                  { grade: "other", label: "Ungraded", color: "#bfbfbf" },
                ].map((g) => {
                  const n =
                    g.grade === "other"
                      ? ungraded
                      : (data?.byGrade[g.grade] ?? 0);
                  return (
                    <div key={g.grade}>
                      <div
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                        }}
                      >
                        <Typography.Text>{g.label}</Typography.Text>
                        <Typography.Text strong>{n}</Typography.Text>
                      </div>
                      <Progress
                        percent={pct(n, data?.unverified ?? 0)}
                        strokeColor={g.color}
                        showInfo={false}
                        size="small"
                      />
                    </div>
                  );
                })}
              </Space>
            )}
          </Card>
        </Col>
        <Col xs={24} lg={14}>
          <Card
            title="Latest alarms"
            loading={loading}
            className="dash-latest"
            style={{ height: "100%" }}
            // The rows carry their own padding, so the body only needs a little above and below.
            styles={{ body: { padding: loading ? undefined : "8px 24px" } }}
            actions={[
              <a
                key="queue"
                className="dash-queue-link"
                onClick={() => navigate("/alarm-queue")}
              >
                View all {data ? data.total.toLocaleString() : ""} alarms in the
                queue
                <ArrowRightOutlined />
              </a>,
            ]}
          >
            {data && data.latestAlarms.length === 0 ? (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="No alarms yet."
              />
            ) : (
              <List
                dataSource={data?.latestAlarms ?? []}
                renderItem={(a) => (
                  <List.Item
                    className="dash-alarm-row"
                    role="link"
                    tabIndex={0}
                    onClick={() => navigate(`/alarms/${a.id}`)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") navigate(`/alarms/${a.id}`);
                    }}
                  >
                    <List.Item.Meta
                      title={
                        <span className="dash-alarm-title">
                          {a.station &&
                          a.next_station &&
                          a.station !== a.next_station
                            ? `${a.station} to ${a.next_station}`
                            : (a.station ??
                              a.fault_section ??
                              a.source_alarm_id)}
                          <GradeTag grade={a.grade} />
                        </span>
                      }
                      description={`${a.line_code.toUpperCase()} ${a.train_no}, ${dayjs(
                        a.occurred_at,
                      ).format("D MMM, HH:mm")}${
                        a.fault_value != null
                          ? `, ${a.fault_value}${a.fault_unit ? ` ${a.fault_unit}` : ""}`
                          : ""
                      }`}
                    />
                    <RightOutlined className="dash-alarm-arrow" />
                  </List.Item>
                )}
              />
            )}
          </Card>
        </Col>
      </Row>

      <UploadDemoMediaModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onImported={(eventIds) => {
          load();
          if (eventIds[0]) navigate(`/verify/${eventIds[0]}`);
        }}
      />
    </PageContainer>
  );
}
