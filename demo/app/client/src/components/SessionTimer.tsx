import { ClockCircleOutlined } from "@ant-design/icons";
import { Button, Modal, Typography } from "antd";
import { useEffect, useRef, useState } from "react";
import { fetchMe, type Me, type SessionInfo } from "../api";

/** Warn this long before the session ends. */
const WARN_MS = 2 * 60_000;

export function formatRemaining(ms: number) {
  const total = Math.max(0, Math.ceil(ms / 1000));
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

/**
 * Counts down to the end of the session, as the backend asks: from `session.ends_at`, without
 * polling /auth/me (that would count as activity and the idle time-out would never fire).
 *
 * Every call to the backend is activity there, so the client moves its own idle deadline
 * forward on each one ("oacs-activity"), capped at the session's maximum. Calls to the demo
 * server are not, and do not. Before the
 * end it warns, and the user can stay signed in (one /auth/me call) or sign out.
 */
export function useSessionCountdown(
  session: SessionInfo | null,
  onRefreshed: (me: Me) => void,
  onEnded: () => void,
) {
  const [endsAt, setEndsAt] = useState<number | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const ended = useRef(false);

  useEffect(() => {
    ended.current = false;
    setEndsAt(session ? Date.parse(session.ends_at) : null);
  }, [session]);

  useEffect(() => {
    if (!session) return;
    const maxEnd = Date.parse(session.expires_at);
    const idleMs = session.idle_timeout_seconds * 1000;
    const onActivity = () => setEndsAt(Math.min(maxEnd, Date.now() + idleMs));
    window.addEventListener("oacs-activity", onActivity);
    return () => window.removeEventListener("oacs-activity", onActivity);
  }, [session]);

  useEffect(() => {
    if (endsAt === null) return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [endsAt]);

  const remaining = endsAt === null ? null : endsAt - now;

  useEffect(() => {
    if (remaining !== null && remaining <= 0 && !ended.current) {
      ended.current = true;
      onEnded();
    }
  }, [remaining, onEnded]);

  const staySignedIn = async () => {
    const me = await fetchMe().catch(() => null);
    if (me) onRefreshed(me);
    else onEnded();
  };

  // Activity no longer helps once the idle deadline has reached the session's hard limit.
  const atMaximum =
    session !== null && endsAt !== null && endsAt >= Date.parse(session.expires_at) - 1000;

  return { remaining, atMaximum, staySignedIn };
}

export function SessionWarning({
  remaining,
  atMaximum,
  onStay,
  onSignOut,
}: {
  remaining: number | null;
  atMaximum: boolean;
  onStay: () => void;
  onSignOut: () => void;
}) {
  const open = remaining !== null && remaining > 0 && remaining <= WARN_MS;
  return (
    <Modal
      open={open}
      title={
        <span>
          <ClockCircleOutlined style={{ marginRight: 8 }} />
          Your session is about to end
        </span>
      }
      closable={false}
      maskClosable={false}
      centered
      width={420}
      footer={
        atMaximum
          ? [
              <Button key="ok" type="primary" onClick={onSignOut}>
                Sign out now
              </Button>,
            ]
          : [
              <Button key="out" onClick={onSignOut}>
                Sign out
              </Button>,
              <Button key="stay" type="primary" onClick={onStay}>
                Stay signed in
              </Button>,
            ]
      }
    >
      <Typography.Paragraph style={{ marginBottom: 0 }}>
        {atMaximum
          ? "Your session has reached its maximum length. Save your work: you will be signed out in "
          : "You have been inactive for a while. You will be signed out in "}
        <Typography.Text strong>{formatRemaining(remaining ?? 0)}</Typography.Text>.
      </Typography.Paragraph>
    </Modal>
  );
}
