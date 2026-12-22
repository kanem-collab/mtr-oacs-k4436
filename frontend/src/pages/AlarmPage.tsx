import { ArrowLeftOutlined, LeftOutlined, RightOutlined, UploadOutlined } from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import { Button, Empty, Image, Result, Spin, Tooltip, theme } from "antd";
import dayjs from "dayjs";
import { useCallback, useEffect, useState, type CSSProperties } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { BACKEND_ORIGIN, fetchAlarm, type AlarmDetail } from "../api";
import { AddAlarmFilesModal } from "../components/AddAlarmFilesModal";
import { useCan } from "../me";
import { LINES, OpmsDetails } from "./verification/OpmsDetails";
import { useReviewNav } from "./verification/useReviewNav";
import "./verification/verification.css";

const go = (then: () => void) => then();

/** An alarm the review tools do not cover: its OPMS record, and whatever video and images we have. */
export function AlarmPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { token } = theme.useToken();
  const canImport = useCan("data.import");
  const [alarm, setAlarm] = useState<AlarmDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const nav = useReviewNav(alarm?.source_alarm_id, go, () => {});

  const load = useCallback(() => {
    let current = true;
    setError(null);
    fetchAlarm(id!).then(
      (a) => current && setAlarm(a),
      (e: Error) => current && setError(e.message),
    );
    return () => {
      current = false;
    };
  }, [id]);
  useEffect(() => {
    setAlarm(null);
    return load();
  }, [load]);

  const vars = {
    "--vf-primary": token.colorPrimary,
    "--vf-primary-bg": token.colorPrimaryBg,
    "--vf-text": token.colorText,
    "--vf-text-2": token.colorTextSecondary,
    "--vf-text-3": token.colorTextTertiary,
    "--vf-border": token.colorBorderSecondary,
    "--vf-split": token.colorSplit,
    "--vf-bg": token.colorBgContainer,
    "--vf-fill": token.colorFillTertiary,
    "--vf-fill-soft": token.colorFillQuaternary,
  } as CSSProperties;

  if (error || !alarm) {
    return (
      <PageContainer pageHeaderRender={false}>
        {error ? (
          <Result
            status="warning"
            title="Could not load this alarm"
            subTitle={error}
            extra={<Button onClick={() => navigate("/alarm-queue")}>Go to Alarm Queue</Button>}
          />
        ) : (
          <div style={{ display: "flex", justifyContent: "center", padding: 64 }}>
            <Spin size="large" />
          </div>
        )}
      </PageContainer>
    );
  }

  const line = LINES[alarm.line_code];
  return (
    <PageContainer pageHeaderRender={false}>
      <div className="vf-page" style={vars}>
        <div className="vf-head">
          <div style={{ minWidth: 0 }}>
            <button type="button" className="vf-back" onClick={() => navigate("/alarm-queue")}>
              <ArrowLeftOutlined /> Alarm Queue
            </button>
            <div className="vf-title-row">
              <h1 className="vf-title">
                Alarm <span className="vf-title-id">{alarm.source_alarm_id}</span>
              </h1>
            </div>
            <div className="vf-meta">
              <span className="vf-line-dot" style={{ background: line?.color ?? token.colorBorder }} />
              <span>
                {line?.name ?? alarm.line_code.toUpperCase()} · {alarm.train_no}
                {alarm.fault_section ? ` · ${alarm.fault_section.replace(/\s+-\s+/, " → ")}` : ""}
                {` · ${dayjs(alarm.occurred_at).format("D MMM YYYY, HH:mm")}`}
              </span>
            </div>
          </div>
          <div className="vf-actions">
            {canImport && !alarm.media_complete && (
              <Button icon={<UploadOutlined />} onClick={() => setAdding(true)}>
                Add files
              </Button>
            )}
            {nav.inList && (
              <div className="vf-nav">
                <Tooltip title="Previous alarm">
                  <Button icon={<LeftOutlined />} aria-label="Previous alarm" disabled={!nav.prev} onClick={nav.goPrev} />
                </Tooltip>
                <span className="vf-nav-pos" aria-live="polite">
                  {nav.position.toLocaleString()} <span>of {nav.total.toLocaleString()}</span>
                </span>
                <Button type="primary" loading={nav.loadingMore} disabled={!nav.hasNext} onClick={() => void nav.goNext()}>
                  Next alarm <RightOutlined />
                </Button>
              </div>
            )}
          </div>
        </div>

        <div className="vf-grid">
          <div className="vf-main">
            <div className="vf-stage">
              <div className="vf-stage-videos">
                <Camera alarm={alarm} camera="left" />
                <Camera alarm={alarm} camera="right" />
              </div>
            </div>
            <Stills alarm={alarm} />
            {alarm.media.length === 0 && (
              <div className="vf-section-hint">
                There are no files for this alarm yet. They may still be downloading, or OPMS may have none.{" "}
                <Button type="link" size="small" onClick={load}>
                  Check again
                </Button>
              </div>
            )}
          </div>
          <aside className="vf-side">
            <section className="vf-section">
              <div className="vf-tab-body">
                <OpmsDetails alarm={alarm} />
              </div>
            </section>
          </aside>
        </div>
      </div>
      <AddAlarmFilesModal alarm={adding ? alarm : null} onClose={() => setAdding(false)} onAdded={load} />
    </PageContainer>
  );
}

/** The cameras' images as thumbnails; click one to see it full size. */
function Stills({ alarm }: { alarm: AlarmDetail }) {
  const images = alarm.media
    .filter((m) => m.kind === "image" && m.variant === "original")
    .sort((a, b) => a.camera.localeCompare(b.camera));
  if (!images.length) return null;
  return (
    <section className="vf-section" style={{ padding: 16 }}>
      <div className="vf-kv-title">Images</div>
      <Image.PreviewGroup>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
          {images.map((m) => {
            const name = m.camera === "left" ? "Left camera" : "Right camera";
            return (
              <figure key={m.id} style={{ margin: 0 }}>
                <Image
                  src={`${BACKEND_ORIGIN}${m.url}`}
                  alt={name}
                  width={192}
                  height={108}
                  style={{ objectFit: "cover", borderRadius: 8 }}
                />
                <figcaption className="vf-section-hint" style={{ marginTop: 4 }}>
                  {name}
                </figcaption>
              </figure>
            );
          })}
        </div>
      </Image.PreviewGroup>
    </section>
  );
}

/** One camera's video, with its image until it plays; the image alone, or a placeholder. */
function Camera({ alarm, camera }: { alarm: AlarmDetail; camera: "left" | "right" }) {
  const [failed, setFailed] = useState(false);
  const url = (kind: string) => {
    const files = alarm.media.filter((m) => m.kind === kind && m.camera === camera);
    // The browser copy, where there is one, plays in every browser.
    const file = files.find((m) => m.variant === "browser") ?? files[0];
    return file && `${BACKEND_ORIGIN}${file.url}`;
  };
  const video = url("video");
  const image = url("image");
  const name = camera === "left" ? "Left" : "Right";
  const fill: CSSProperties = { width: "100%", height: "100%", objectFit: "contain", display: "block" };
  return (
    <div className="vf-video" style={{ cursor: "default" }}>
      {video && !failed ? (
        <video
          key={video}
          src={video}
          poster={image}
          controls
          muted
          playsInline
          preload="metadata"
          aria-label={`${name} camera video`}
          style={fill}
          onError={() => setFailed(true)}
        />
      ) : image ? (
        <img src={image} alt={`${name} camera`} style={fill} />
      ) : (
        <div style={{ ...fill, display: "grid", placeItems: "center" }}>
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={
              <span style={{ color: "#a6a6a6" }}>
                {failed ? `${name} video could not be played` : `No ${camera} camera video yet`}
              </span>
            }
          />
        </div>
      )}
    </div>
  );
}
