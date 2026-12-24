import { CheckCircleFilled, DownloadOutlined } from "@ant-design/icons";
import { PageContainer } from "@ant-design/pro-components";
import { App, Button, Checkbox, Empty, Table, Tooltip, theme } from "antd";
import type { ColumnsType } from "antd/es/table";
import dayjs from "dayjs";
import { useCallback, useEffect, useMemo, useState, type CSSProperties } from "react";
import {
  downloadRunSnapshot,
  fetchRunPreview,
  fetchTrainingCoverage,
  fetchTrainingRuns,
  startTrainingRun,
  type CoverageRow,
  type RunPreview,
  type TrainingCoverage,
  type TrainingRun,
} from "../api";
import { PageHead } from "../components/ListPage";
import { useThemeMode } from "../main";
import { PageLoader } from "../components/PageLoader";
import "./modelTraining.css";

const FALSE_ALARM = "false_alarm";
const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err));
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** Where a class stands against its target of boxed alarms. */
function coverageOf(row: CoverageRow, target: number) {
  if (row.boxed === 0) return { text: "No boxes yet", tone: "none" } as const;
  if (row.group === FALSE_ALARM) return { text: "Nothing to box", tone: "none" } as const;
  return row.boxed >= target ? ({ text: "Well covered", tone: "good" } as const) : ({ text: "Needs more", tone: "low" } as const);
}

/** Model Training: choose the classes the next model learns, start a run, and hand it on. */
export function ModelTrainingPage() {
  const { token } = theme.useToken();
  const { dark } = useThemeMode();
  const { message, modal } = App.useApp();
  const [coverage, setCoverage] = useState<TrainingCoverage | null>(null);
  const [runs, setRuns] = useState<TrainingRun[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [chosen, setChosen] = useState<string[] | null>(null);
  const [preview, setPreview] = useState<RunPreview | null>(null);
  const [starting, setStarting] = useState(false);

  const load = useCallback(async () => {
    try {
      const [found, list] = await Promise.all([fetchTrainingCoverage(), fetchTrainingRuns()]);
      setCoverage(found);
      setRuns(list);
      setError(null);
      // Start from the classes that still need examples: well-covered ones stay out.
      setChosen(
        (c) =>
          c ??
          found.rows
            .filter((r) => r.boxed > 0 && (r.group === FALSE_ALARM || r.boxed < found.targets.training))
            .map((r) => r.group),
      );
    } catch (err) {
      setError(`Could not load: ${errorText(err)}`);
    }
  }, []);
  useEffect(() => void load(), [load]);

  useEffect(() => {
    if (!chosen) return;
    let live = true;
    fetchRunPreview(chosen)
      .then((p) => live && setPreview(p))
      .catch(() => live && setPreview(null));
    return () => {
      live = false;
    };
  }, [chosen]);

  const target = coverage?.targets.training ?? 25;
  const rows = coverage?.rows ?? [];
  const names = useMemo(() => new Map(rows.map((r) => [r.group, r.name])), [rows]);
  const picked = rows.filter((r) => chosen?.includes(r.group));
  const skipped = rows.filter((r) => r.boxed > 0 && !chosen?.includes(r.group));
  const toggle = (group: string) =>
    setChosen((c) => (c ?? []).includes(group) ? (c ?? []).filter((g) => g !== group) : [...(c ?? []), group]);

  const start = () =>
    modal.confirm({
      title: "Start a retraining run?",
      content: `It keeps a fixed copy of ${plural(preview?.alarms ?? 0, "boxed alarm")} from ${plural(picked.length, "class", "classes")}, for the ML team to train from.`,
      okText: "Start run",
      onOk: async () => {
        setStarting(true);
        try {
          const run = await startTrainingRun(chosen ?? []);
          message.success(`Run ${run.number} started with ${plural(run.alarms, "alarm")}`);
          await load();
        } catch (err) {
          message.error(`Could not start the run: ${errorText(err)}`);
        } finally {
          setStarting(false);
        }
      },
    });

  const download = async (run: TrainingRun) => {
    try {
      await downloadRunSnapshot(run);
    } catch (err) {
      message.error(`Could not download run ${run.number}: ${errorText(err)}`);
    }
  };

  const runColumns: ColumnsType<TrainingRun> = [
    { title: "Run", dataIndex: "number", width: 72, render: (n: number) => <strong>Run {n}</strong> },
    {
      title: "Started",
      key: "started",
      width: 140,
      render: (_, r) => (
        <div className="mt-cell">
          <span className="mt-nowrap">{dayjs(r.started_at).format("D MMM YYYY, HH:mm")}</span>
          <span className="mt-muted">{r.started_by}</span>
        </div>
      ),
    },
    { title: "Classes", key: "classes", render: (_, r) => r.groups.map((g) => names.get(g) ?? g).join(", ") },
    {
      title: "Learns from",
      key: "size",
      width: 120,
      onHeaderCell: () => ({ style: { whiteSpace: "nowrap" } }),
      render: (_, r) => (
        <div className="mt-cell">
          <span>{plural(r.alarms, "alarm")}</span>
          <span className="mt-muted">
            {plural(r.clips, "clip")}, {plural(r.boxes, "box", "boxes")}
          </span>
        </div>
      ),
    },
    {
      title: "Status",
      dataIndex: "status",
      width: 160,
      render: (s: string) => (
        <Tooltip title="Nothing trains on the boxes yet: the ML team trains from the run's file.">
          <span className="mt-tag mt-tag-info">{s === "waiting" ? "Waiting for training" : s}</span>
        </Tooltip>
      ),
    },
    {
      title: "",
      key: "file",
      width: 64,
      align: "right",
      render: (_, r) => (
        <Tooltip title="Download the run's file for the ML team">
          <Button icon={<DownloadOutlined />} aria-label={`Download run ${r.number}`} onClick={() => void download(r)} />
        </Tooltip>
      ),
    },
  ];

  const surface: CSSProperties = { background: token.colorBgContainer, borderColor: token.colorBorderSecondary };
  const ready = (preview?.alarms ?? 0) > 0;

  return (
    <PageContainer pageHeaderRender={false}>
      <PageHead
        title="Model Training"
        lede="Choose which classes the next model learns from, start a run, and hand it to the ML team."
      />
      {error ? (
        <div role="alert" className="mt-card mt-error" style={{ ...surface, color: token.colorError }}>
          {error}
          <Button size="small" onClick={() => void load()}>
            Try again
          </Button>
        </div>
      ) : !coverage || !chosen ? (
        <div style={{ padding: "64px 0" }}>
          <PageLoader />
        </div>
      ) : (
        <div className={`mt-layout${dark ? " mt-dark" : ""}`}>
          <div className="mt-main">
            <section className="mt-card" style={surface}>
              <h2>Classes to include</h2>
              <p className="mt-lede">
                Tick the classes to train. A class with {target} boxed alarms is well covered: leave it out so new examples
                go to the weak ones.
              </p>
              <div className="mt-classes" role="group" aria-label="Classes to include">
                <div className="mt-row mt-row-head" aria-hidden="true">
                  <span />
                  <span>Class</span>
                  <span>Boxed</span>
                  <span className="mt-num">Held</span>
                  <span>Coverage</span>
                </div>
                {rows.map((r) => {
                  const cov = coverageOf(r, target);
                  const on = chosen.includes(r.group);
                  const id = `mt-${r.group}`;
                  return (
                    <div key={r.group} className={`mt-row${on ? " mt-row-on" : ""}`}>
                      <Checkbox id={id} checked={on} disabled={r.boxed === 0} onChange={() => toggle(r.group)} />
                      <label htmlFor={id} className="mt-name">
                        <span className="mt-swatch" style={{ background: r.colour ?? token.colorTextQuaternary }} />
                        {r.name}
                      </label>
                      {r.group === FALSE_ALARM ? (
                        <span className="mt-num-left">{r.boxed}</span>
                      ) : (
                        <span className="mt-boxed">
                          <span className="mt-boxed-n">
                            {r.boxed}/{target}
                          </span>
                          <span className="mt-bar" style={{ background: token.colorFillSecondary }}>
                            <span
                              style={{
                                width: `${Math.min(100, (r.boxed / target) * 100)}%`,
                                background: cov.tone === "good" ? token.colorSuccess : token.colorPrimary,
                              }}
                            />
                          </span>
                        </span>
                      )}
                      <span className="mt-num">{r.hold}</span>
                      <span>
                        <span className={`mt-tag mt-tag-${cov.tone}`}>{cov.text}</span>
                      </span>
                    </div>
                  );
                })}
              </div>
            </section>

            <section className="mt-card" style={surface}>
              <h2>Runs</h2>
              {runs && runs.length ? (
                <div className="mt-table">
                  <Table<TrainingRun> rowKey="id" size="middle" columns={runColumns} dataSource={runs} pagination={false} scroll={{ x: 720 }} />
                </div>
              ) : (
                <Empty
                  image={Empty.PRESENTED_IMAGE_SIMPLE}
                  description="No runs yet. Each run you start is listed here with its classes, how many alarms it learns from, and who started it."
                />
              )}
            </section>
          </div>

          <aside className="mt-card mt-summary" style={surface}>
            <h2>Start retraining</h2>
            <p className="mt-lede">The run learns from the boxed alarms of the ticked classes.</p>
            <div className="mt-big">{preview ? preview.alarms : "–"}</div>
            <div className="mt-muted">
              boxed {preview?.alarms === 1 ? "alarm" : "alarms"}
              {preview ? `, ${plural(preview.clips, "clip")}, ${plural(preview.boxes, "box", "boxes")}` : ""}
            </div>
            <ul className="mt-picked">
              {picked.map((r) => (
                <li key={r.group}>
                  <span className="mt-swatch" style={{ background: r.colour ?? token.colorTextQuaternary }} />
                  <span className="mt-grow">{r.name}</span>
                  <span className="mt-muted">{r.boxed}</span>
                </li>
              ))}
            </ul>
            <div className="mt-notes">
              <div>Skipped: {skipped.length ? skipped.map((r) => r.name).join(", ") : "none"}</div>
              <div>Never included: alarms kept for testing, held, or not boxed yet</div>
            </div>
            <Button type="primary" block size="large" disabled={!ready} loading={starting} onClick={start} style={{ marginTop: 18 }}>
              Start retraining
            </Button>
            <p className="mt-foot">
              {ready ? (
                <>
                  <CheckCircleFilled style={{ color: token.colorSuccess, marginRight: 6 }} />
                  Saves a fixed copy of these alarms and their boxes. Download it from Runs for the ML team; training
                  itself is connected later.
                </>
              ) : (
                "Tick a class with boxed alarms to start a run."
              )}
            </p>
          </aside>
        </div>
      )}
    </PageContainer>
  );
}
