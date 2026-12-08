import { LockOutlined, UserOutlined } from "@ant-design/icons";
import { App, Button, Card, Form, Input, Typography } from "antd";
import { login, setToken } from "../api";

export function LoginPage({ onSuccess }: { onSuccess: (username: string) => void }) {
  const { message } = App.useApp();

  const submit = async (values: { username: string; password: string }) => {
    try {
      const res = await login(values.username, values.password);
      setToken(res.token);
      onSuccess(res.username);
    } catch {
      message.error("That username or password is not recognised.");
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
        <Form layout="vertical" onFinish={submit} requiredMark={false}>
          <Form.Item name="username" rules={[{ required: true, message: "Enter your username" }]}>
            <Input prefix={<UserOutlined />} placeholder="Username" autoFocus />
          </Form.Item>
          <Form.Item name="password" rules={[{ required: true, message: "Enter your password" }]}>
            <Input.Password prefix={<LockOutlined />} placeholder="Password" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block>
            Sign in
          </Button>
        </Form>
        <Typography.Paragraph type="secondary" style={{ margin: "16px 0 0", fontSize: 12 }}>
          This local portal signs in as <Typography.Text code>oacs</Typography.Text> /{" "}
          <Typography.Text code>oacs</Typography.Text>.
        </Typography.Paragraph>
      </Card>
    </div>
  );
}
