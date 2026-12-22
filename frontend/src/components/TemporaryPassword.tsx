import { Button, Form, Input, Space, Typography } from "antd";

const MIN_LENGTH = 12; // the backend's policy; it checks again
// Without characters that are easily misread: 0 O 1 l I.
const ALPHABET = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789";

function generatePassword(length = 16): string {
  let password = "";
  while (password.length < length) {
    // Drop values past the last whole multiple, so every character is equally likely.
    const [n] = crypto.getRandomValues(new Uint8Array(1));
    if (n < 256 - (256 % ALPHABET.length)) password += ALPHABET[n % ALPHABET.length];
  }
  return password;
}

/** The form's `password` field: typed or generated, and shown so it can be passed on. */
export function TemporaryPassword() {
  const form = Form.useFormInstance();
  const password = Form.useWatch<string | undefined>("password", form);
  return (
    <Form.Item
      label="Temporary password"
      required
      extra="Pass it on yourself. They must choose their own when they sign in."
    >
      <Space.Compact block>
        <Form.Item
          name="password"
          noStyle
          rules={[{ required: true, min: MIN_LENGTH, message: `Use at least ${MIN_LENGTH} characters` }]}
        >
          <Input autoComplete="off" spellCheck={false} aria-label="Temporary password" />
        </Form.Item>
        <Button
          onClick={() => {
            form.setFieldValue("password", generatePassword());
            void form.validateFields(["password"]);
          }}
        >
          Generate
        </Button>
      </Space.Compact>
      {password && (
        <Typography.Text copyable={{ text: password }} type="secondary" style={{ fontSize: 12 }}>
          Copy password
        </Typography.Text>
      )}
    </Form.Item>
  );
}
