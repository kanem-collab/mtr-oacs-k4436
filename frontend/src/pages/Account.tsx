import { PageContainer } from "@ant-design/pro-components";
import { Card, Col, Descriptions, Row, Space, Tag, Typography } from "antd";
import type { Me } from "../api";
import { ChangePasswordForm } from "../components/ChangePassword";
import { PageHead } from "../components/ListPage";
import { useMe } from "../me";

/** The signed-in user's own details, what they may do, and their password. */
export function AccountPage({ onChanged }: { onChanged: (me: Me) => void }) {
  const { user, roles, lines } = useMe();
  return (
    <PageContainer pageHeaderRender={false}>
      <PageHead
        title="My account"
        lede="Your details and access. Ask an administrator if any of it needs to change."
      />
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={14}>
          <Card title="Details">
            <Descriptions
              column={1}
              colon={false}
              labelStyle={{ width: 140 }}
              items={[
                { key: "name", label: "Name", children: user.display_name },
                { key: "username", label: "Username", children: user.username },
                { key: "email", label: "Email", children: user.email ?? "—" },
                {
                  key: "roles",
                  label: "Roles",
                  children: (
                    <Space size={[4, 4]} wrap>
                      {roles.map((r) => (
                        <Tag key={r.code} bordered={false}>
                          {r.name}
                        </Tag>
                      ))}
                    </Space>
                  ),
                },
                {
                  key: "lines",
                  label: "Lines",
                  children: (
                    <div>
                      <div>{lines.length ? lines.map((l) => l.toUpperCase()).join(", ") : "All lines"}</div>
                      {lines.length > 0 && (
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          The Alarm Queue starts with these. You can still look at any line.
                        </Typography.Text>
                      )}
                    </div>
                  ),
                },
              ]}
            />
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card title="Change password">
            <Typography.Paragraph type="secondary">
              Changing it signs you out everywhere else.
            </Typography.Paragraph>
            <ChangePasswordForm onChanged={onChanged} />
          </Card>
        </Col>
      </Row>
    </PageContainer>
  );
}
