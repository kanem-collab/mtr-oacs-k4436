import { Button, Card, Form, Input, Modal, Typography } from "antd";
import { useState } from "react";
import { ApiError, changePassword, type Me } from "../api";

// The backend's policy (services/auth/passwords.py); it checks again.
const MIN_LENGTH = 12;

interface Values {
  current: string;
  next: string;
  repeat: string;
}

function ChangePasswordForm({ onChanged }: { onChanged: (me: Me) => void }) {
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const submit = async ({ current, next }: Values) => {
    setSaving(true);
    setError(null);
    try {
      onChanged(await changePassword(current, next));
    } catch (err) {
      setError(
        err instanceof ApiError && err.code
          ? err.message
          : "Could not change the password. Try again in a moment.",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <Form<Values> layout="vertical" requiredMark={false} onFinish={submit}>
      <Form.Item
        name="current"
        label="Current password"
        rules={[{ required: true, message: "Enter your current password" }]}
      >
        <Input.Password autoFocus autoComplete="current-password" />
      </Form.Item>
      <Form.Item
        name="next"
        label="New password"
        extra={`At least ${MIN_LENGTH} characters`}
        rules={[{ required: true, min: MIN_LENGTH, message: `Use at least ${MIN_LENGTH} characters` }]}
      >
        <Input.Password autoComplete="new-password" />
      </Form.Item>
      <Form.Item
        name="repeat"
        label="Repeat new password"
        dependencies={["next"]}
        rules={[
          { required: true, message: "Repeat the new password" },
          ({ getFieldValue }) => ({
            validator: (_, value) =>
              !value || value === getFieldValue("next")
                ? Promise.resolve()
                : Promise.reject(new Error("The passwords do not match")),
          }),
        ]}
      >
        <Input.Password autoComplete="new-password" />
      </Form.Item>
      <Button type="primary" htmlType="submit" loading={saving} block>
        Change password
      </Button>
      {error && (
        <Typography.Text type="danger" role="alert" style={{ display: "block", marginTop: 12 }}>
          {error}
        </Typography.Text>
      )}
    </Form>
  );
}

/** The whole page, for someone signed in with a temporary password. */
export function ChangePasswordPage({
  onChanged,
  onSignOut,
}: {
  onChanged: (me: Me) => void;
  onSignOut: () => void;
}) {
  return (
    <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 24 }}>
      <Card style={{ width: "100%", maxWidth: 420 }}>
        <Typography.Title level={4} style={{ marginTop: 0 }}>
          Choose your own password
        </Typography.Title>
        <Typography.Paragraph type="secondary">
          You signed in with a temporary password. Change it to continue.
        </Typography.Paragraph>
        <ChangePasswordForm onChanged={onChanged} />
        <Button type="link" block onClick={onSignOut} style={{ marginTop: 8 }}>
          Sign out
        </Button>
      </Card>
    </div>
  );
}

export function ChangePasswordModal({
  open,
  onClose,
  onChanged,
}: {
  open: boolean;
  onClose: () => void;
  onChanged: (me: Me) => void;
}) {
  return (
    <Modal title="Change password" open={open} onCancel={onClose} footer={null} width={420} destroyOnClose>
      <ChangePasswordForm onChanged={onChanged} />
    </Modal>
  );
}
