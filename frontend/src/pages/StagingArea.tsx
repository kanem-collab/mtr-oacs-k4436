import { CheckCircleFilled } from "@ant-design/icons";
import { App, Button, Empty, Segmented, Spin, Tooltip, theme } from "antd";
import { useCallback, useEffect, useState } from "react";
import { fetchStaging, mediaUrl, releaseStagingGroup, setHoldThreshold, type Staging, type StagingGroup } from "../api";
import { useThemeMode } from "../main";
import { SendModal } from "./trainingSend";
import "./trainingData.css";

const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err));
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/**
 * Training Data → Staging area. Unusual alarms the admin held wait here, grouped by class, until
 * enough similar ones have built up; then the group goes to Label Studio together.
 */
export function StagingArea({ onChanged, openHeld }: { onChanged: () => void; openHeld: (group: string) => void }) {
  const { token } = theme.useToken();
  const { dark } = useThemeMode();
  const { message, modal } = App.useApp();
  const [staging, setStaging] = useState<Staging | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [releasing, setReleasing] = useState<StagingGroup | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setStaging(await fetchStaging());
      setError(null);
    } catch (err) {
      setError(`Could not load the staging area: ${errorText(err)}`);
    }
  }, []);
  useEffect(() => void load(), [load]);

  const changeThreshold = async (n: number) => {
    try {
      await setHoldThreshold(n);
      await load();
    } catch (err) {
      message.error(`Could not change the threshold: ${errorText(err)}`);
    }
  };

  const release = async (group: StagingGroup, cameras: Array<"left" | "right">) => {
    setBusy(true);
    try {
      const outcome = await releaseStagingGroup(group.group, cameras);
      if (outcome.done.length) message.success(`${plural(outcome.done.length, "alarm")} of ${group.name} sent to Label Studio`);
      if (outcome.failed.length) {
        const label = (id: string) => group.alarms.find((a) => a.alarm_id === id)?.source_alarm_id ?? id;
        modal.warning({
          title: `${plural(outcome.failed.length, "alarm")} not sent`,
          content: (
            <ul className="td-failures">
              {outcome.failed.map((f) => (
                <li key={f.alarm_id}>
                  <strong>Alarm {label(f.alarm_id)}:</strong> {f.message}
                </li>
              ))}
            </ul>
          ),
        });
      }
      await load();
      onChanged();
    } catch (err) {
      message.error(`Could not release ${group.name}: ${errorText(err)}`);
    } finally {
      setBusy(false);
      setReleasing(null);
    }
  };

  if (error) {
    return (
      <div role="alert" className="td-card td-error" style={{ background: token.colorBgContainer, borderColor: token.colorBorderSecondary, color: token.colorError }}>
        {error}
        <Button size="small" onClick={() => void load()}>
          Try again
        </Button>
      </div>
    );
  }
  if (!staging) return <Spin style={{ display: "block", margin: "64px auto" }} />;

  const { threshold } = staging;
  return (
    <section
      className={`td-card td-staging${dark ? " td-dark" : ""}`}
      style={{ background: token.colorBgContainer, borderColor: token.colorBorderSecondary }}
    >
      <header className="td-staging-head">
        <p>
          Unusual alarms you hold wait here, grouped by class. One odd example teaches the model little, so a group goes
          to Label Studio together once it has {threshold} similar alarms.
        </p>
        <div className="td-threshold">
          <span id="td-threshold">Release at</span>
          <Segmented
            aria-labelledby="td-threshold"
            value={threshold}
            onChange={(v) => void changeThreshold(Number(v))}
            options={Array.from({ length: staging.max - staging.min + 1 }, (_, i) => staging.min + i)}
          />
          <span>similar</span>
        </div>
      </header>

      {staging.groups.length === 0 ? (
        <Empty
          className="td-empty"
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description="Nothing is held. Hold an unusual alarm on the Alarms tab and it waits here."
        />
      ) : (
        <div className="td-groups">
          {staging.groups.map((g) => {
            const missing = Math.max(0, threshold - g.count);
            const slots = Math.max(threshold, Math.min(g.count, 10));
            return (
              <article
                key={g.group}
                className="td-group"
                style={{ borderColor: g.ready ? token.colorSuccessBorder : token.colorBorderSecondary }}
              >
                <div className="td-group-head">
                  <span className="td-swatch" style={{ background: g.colour ?? token.colorTextQuaternary }} />
                  <strong>{g.name}</strong>
                  {g.ready ? (
                    <span className="td-group-state" style={{ color: token.colorSuccess }}>
                      <CheckCircleFilled /> Ready
                    </span>
                  ) : (
                    <span className="td-group-state td-muted">Waiting</span>
                  )}
                </div>
                <div className="td-slots" aria-hidden="true">
                  {Array.from({ length: slots }, (_, i) => {
                    const a = g.alarms[i];
                    return a?.image ? (
                      <img key={i} src={mediaUrl(a.image)} alt="" loading="lazy" />
                    ) : (
                      <span key={i} className={a ? "td-slot td-slot-held" : "td-slot"} />
                    );
                  })}
                </div>
                <div className="td-group-count">
                  <span>
                    <strong>{g.count}</strong> of {threshold} similar
                    {g.count > slots && <span className="td-muted"> (+{g.count - slots} more)</span>}
                  </span>
                  <Button type="link" size="small" onClick={() => openHeld(g.group)}>
                    See alarms
                  </Button>
                </div>
                <span className="td-progress" style={{ background: token.colorFillSecondary, marginLeft: 0 }}>
                  <span style={{ width: `${Math.min(100, (g.count / threshold) * 100)}%`, background: g.ready ? token.colorSuccess : token.colorPrimary }} />
                </span>
                {g.ready ? (
                  <Button type="primary" block disabled={busy} onClick={() => setReleasing(g)}>
                    Release {g.count} to Label Studio
                  </Button>
                ) : (
                  <Tooltip title={`Hold ${plural(missing, "more similar alarm")} to release this group`}>
                    <Button block disabled>
                      Needs {missing} more
                    </Button>
                  </Tooltip>
                )}
              </article>
            );
          })}
        </div>
      )}

      <SendModal
        alarms={releasing?.alarms ?? null}
        busy={busy}
        onCancel={() => setReleasing(null)}
        onSend={async (cameras) => {
          if (releasing) await release(releasing, cameras);
        }}
      />
    </section>
  );
}
