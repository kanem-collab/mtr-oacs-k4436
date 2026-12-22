import {
  LockOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { Button, Divider, Form, Grid, Input, Typography, theme } from "antd";
import { useEffect, useState } from "react";
import { ApiError, SSO_LOGIN_URL, fetchSso, login, type Me } from "../api";

function signInError(err: unknown): string {
  if (err instanceof ApiError) {
    switch (err.code) {
      // The backend's own wording: one message for unknown user and wrong password,
      // the lockout message names the wait, the disabled message says who to contact.
      case "invalid_credentials":
      case "account_locked":
      case "account_disabled":
        return err.message;
    }
    if (err.status >= 500)
      return "The sign-in service is not reachable. Try again in a moment.";
    if (err.status === 401) return "Incorrect username or password";
    if (err.status === 422) return "Enter a username and password.";
    if (err.status === 429)
      return "Too many attempts. Wait a moment and try again.";
  }
  return "Sign-in failed. Check your connection and try again.";
}

// What the backend puts in ?sso_error= when single sign-on did not work.
const SSO_ERRORS: Record<string, string> = {
  no_account: "You have no OACS account yet. Contact your OACS administrator.",
  disabled: "This account is disabled. Contact your OACS administrator.",
  cancelled: "Sign-in was cancelled.",
  unavailable: "Single sign-on is not reachable. Try again in a moment.",
};

function ssoError(): string | null {
  const code = new URLSearchParams(window.location.search).get("sso_error");
  return code && (SSO_ERRORS[code] ?? "Single sign-on did not work. Try again.");
}

export function LoginPage({ onSuccess }: { onSuccess: (me: Me) => void }) {
  const [error, setError] = useState<string | null>(ssoError);
  const [ssoName, setSsoName] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const { token } = theme.useToken();
  // The brand panel shows beside the form on wide screens only.
  const wide = Grid.useBreakpoint().lg ?? false;

  useEffect(() => {
    void fetchSso().then((sso) => setSsoName(sso.enabled ? sso.name : null));
    // The message is on screen; a reload should not bring it back.
    const url = new URL(window.location.href);
    if (url.searchParams.has("sso_error")) {
      url.searchParams.delete("sso_error");
      window.history.replaceState(window.history.state, "", url);
    }
  }, []);

  const submit = async (values: { username: string; password: string }) => {
    setSubmitting(true);
    setError(null);
    try {
      onSuccess(await login(values.username, values.password));
    } catch (err) {
      setError(signInError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        background: token.colorBgContainer,
      }}
    >
      {wide && (
        <div
          style={{
            flex: "1 1 55%",
            position: "relative",
            overflow: "hidden",
            display: "flex",
            flexDirection: "column",
            padding: "40px 56px",
            color: "#fff",
            background:
              "linear-gradient(135deg, #0B1B3A 0%, #10306B 55%, #1677FF 130%)",
          }}
        >
          {/* Faint grid and glow behind the brand panel. */}
          <div
            aria-hidden
            style={{
              position: "absolute",
              inset: 0,
              backgroundImage:
                "linear-gradient(rgba(255,255,255,0.05) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.05) 1px, transparent 1px)",
              backgroundSize: "40px 40px",
              maskImage:
                "radial-gradient(ellipse at 30% 40%, #000 20%, transparent 75%)",
              WebkitMaskImage:
                "radial-gradient(ellipse at 30% 40%, #000 20%, transparent 75%)",
            }}
          />
          <div
            aria-hidden
            style={{
              position: "absolute",
              width: 520,
              height: 520,
              right: -160,
              bottom: -200,
              borderRadius: "50%",
              background:
                "radial-gradient(circle, rgba(22,119,255,0.45), transparent 70%)",
            }}
          />

          {/* One centred column, so the logo, text, picture and footer share a left edge. */}
          <div
            style={{
              position: "relative",
              flex: 1,
              width: "100%",
              maxWidth: 600,
              margin: "0 auto",
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
              gap: 32,
            }}
          >
            <img
              src="/mtr-logo-ondark.png"
              alt="MTR"
              style={{ height: 36, alignSelf: "flex-start" }}
            />

            <div>
              <div
                style={{
                  fontSize: "clamp(26px, 2.4vw, 34px)",
                  fontWeight: 700,
                  lineHeight: 1.2,
                  marginBottom: 16,
                  maxWidth: 520,
                }}
              >
                Overhead Line Alarm Classification System
              </div>
              <div
                style={{
                  fontSize: 15,
                  lineHeight: 1.6,
                  color: "rgba(255,255,255,0.75)",
                  maxWidth: 480,
                }}
              >
                Review OPMS alarms with AI spark detection, verify them against
                the footage, and track how the model performs.
              </div>
              <img
                src="/login-illustration.svg"
                alt=""
                aria-hidden
                style={{
                  display: "block",
                  width: "100%",
                  marginTop: "clamp(20px, 4vh, 40px)",
                }}
              />
            </div>

            {/* Balances the logo, so the text and picture stay centred vertically. */}
            <div aria-hidden style={{ height: 36 }} />
          </div>
        </div>
      )}

      <div
        style={{
          flex: "1 1 45%",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          padding: 32,
          background: wide ? token.colorBgContainer : token.colorBgLayout,
        }}
      >
        <style>{`
          @keyframes oacs-login-in { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
          .oacs-login-form { animation: oacs-login-in 0.45s ease-out both; }
          .oacs-login-form .ant-form-item-label > label { font-weight: 500; }
          .oacs-login-form .ant-input-affix-wrapper { border-radius: 10px; padding-block: 10px; }
          /* Chrome paints autofilled fields its own light blue, as a box inside the input. */
          .oacs-login-form input:-webkit-autofill,
          .oacs-login-form input:-webkit-autofill:hover,
          .oacs-login-form input:-webkit-autofill:focus {
            -webkit-box-shadow: 0 0 0 1000px ${token.colorBgContainer} inset !important;
            -webkit-text-fill-color: ${token.colorText} !important;
            caret-color: ${token.colorText};
            transition: background-color 9999s ease-out 0s;
          }
          .oacs-login-submit { transition: transform 0.15s, box-shadow 0.15s; }
          .oacs-login-submit:not(:disabled):hover { transform: translateY(-1px); box-shadow: 0 10px 24px rgba(22, 119, 255, 0.35) !important; }
          @media (prefers-reduced-motion: reduce) { .oacs-login-form, .oacs-login-submit { animation: none; transition: none; } }
        `}</style>
        <div
          className="oacs-login-form"
          style={{ width: "100%", maxWidth: 380 }}
        >
          <Typography.Title
            level={2}
            style={{ margin: "0 0 8px", fontWeight: 700, letterSpacing: -0.5 }}
          >
            Welcome back
          </Typography.Title>
          <Typography.Text
            type="secondary"
            style={{ display: "block", fontSize: 15, marginBottom: 32 }}
          >
            Sign in to review and verify overhead line alarms.
          </Typography.Text>

          <Form
            layout="vertical"
            size="large"
            onFinish={submit}
            requiredMark={false}
          >
            <Form.Item
              label="Username"
              name="username"
              rules={[{ required: true, message: "Enter your username" }]}
            >
              <Input
                prefix={
                  <UserOutlined
                    style={{
                      color: token.colorTextTertiary,
                      marginInlineEnd: 4,
                    }}
                  />
                }
                placeholder="Enter your username"
                autoComplete="username"
                autoFocus
              />
            </Form.Item>
            <Form.Item
              label="Password"
              name="password"
              rules={[{ required: true, message: "Enter your password" }]}
              style={{ marginBottom: 32 }}
            >
              <Input.Password
                prefix={
                  <LockOutlined
                    style={{
                      color: token.colorTextTertiary,
                      marginInlineEnd: 4,
                    }}
                  />
                }
                placeholder="Enter your password"
                autoComplete="current-password"
              />
            </Form.Item>
            <Button
              className="oacs-login-submit"
              type="primary"
              htmlType="submit"
              block
              loading={submitting}
              style={{
                height: 48,
                borderRadius: 12,
                fontWeight: 600,
                fontSize: 15,
                border: "none",
                background: "linear-gradient(135deg, #1677FF 0%, #10306B 140%)",
                boxShadow: "0 6px 16px rgba(22, 119, 255, 0.25)",
              }}
            >
              Sign in
            </Button>

            {ssoName && (
              <>
                <Divider plain>or</Divider>
                <Button block href={SSO_LOGIN_URL} style={{ height: 48, borderRadius: 12 }}>
                  Continue with {ssoName}
                </Button>
              </>
            )}

            {error ? (
              <Typography.Text
                type="danger"
                role="alert"
                style={{ display: "block", marginTop: 12, textAlign: "center" }}
              >
                {error}
              </Typography.Text>
            ) : null}
          </Form>

          <div
            style={{
              marginTop: 32,
              paddingTop: 20,
              borderTop: `1px solid ${token.colorBorderSecondary}`,
              textAlign: "center",
              fontSize: 13,
              color: token.colorTextTertiary,
            }}
          >
            Trouble signing in? Contact your OACS administrator.
          </div>
        </div>
      </div>
    </div>
  );
}
