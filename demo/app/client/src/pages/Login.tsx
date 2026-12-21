import { LockOutlined, UserOutlined } from "@ant-design/icons";
import { Alert, Button, Card, Form, Input, Typography } from "antd";
import { useState } from "react";
import { ApiError, login, type Me } from "../api";

function signInError(err: unknown): string {
  if (err instanceof ApiError) {
    switch (err.code) {
      // The backend's own wording: one message for unknown user and wrong password,
      // the lockout message names the wait, the disabled message says who to contact.
      case "invalid_credentials":
      case "account_locked":
      case "account_disabled":
        return err.message;
      case "backend_unavailable":
        return "The sign-in service is not reachable. Try again in a moment.";
    }
    if (err.status === 401) return "Incorrect username or password";
    if (err.status === 422) return "Enter a username and password.";
    if (err.status === 429) return "Too many attempts. Wait a moment and try again.";
  }
  return "Sign-in failed. Check your connection and try again.";
}

export function LoginPage({ onSuccess }: { onSuccess: (me: Me) => void }) {
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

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
        alignItems: "center",
        justifyContent: "center",
        background: "#f5f7fb",
      }}
    >
      <Card style={{ width: 380 }}>
        <div style={{ textAlign: "center", marginBottom: 20 }}>
          <img src="/mtr-logo.png" alt="MTR" style={{ height: 42 }} />
          <Typography.Title level={4} style={{ margin: "12px 0 0" }}>
            OACS
          </Typography.Title>
          <Typography.Text type="secondary">Sign in to the alarm review portal</Typography.Text>
        </div>
        {error ? <Alert type="error" showIcon message={error} style={{ marginBottom: 16 }} /> : null}
        <Form layout="vertical" onFinish={submit} requiredMark={false}>
          <Form.Item name="username" rules={[{ required: true, message: "Enter your username" }]}>
            <Input prefix={<UserOutlined />} placeholder="Username" autoComplete="username" autoFocus />
          </Form.Item>
          <Form.Item name="password" rules={[{ required: true, message: "Enter your password" }]}>
            <Input.Password prefix={<LockOutlined />} placeholder="Password" autoComplete="current-password" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block loading={submitting}>
            Sign in
          </Button>
        </Form>
      </Card>
    </div>
  );
}
