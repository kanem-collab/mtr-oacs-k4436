import {
  ApiOutlined,
  BulbFilled,
  BulbOutlined,
  DashboardOutlined,
  ExperimentOutlined,
  SettingOutlined,
  ThunderboltFilled,
  UnorderedListOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { ProConfigProvider, ProLayout } from "@ant-design/pro-components";
import { Button, Input, Popover, Space, Tag, Tooltip, Typography } from "antd";
import { useEffect, useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useReviewer, useThemeMode } from "./main";
import { AdminPage } from "./pages/Admin";
import { AlarmQueue } from "./pages/AlarmQueue";
import { Dashboard } from "./pages/Dashboard";
import { ModelPerformancePage } from "./pages/ModelPerformance";
import { Verification } from "./pages/Verification";
import { kodiflyTokens } from "./theme";

const menuRoute = {
  path: "/",
  routes: [
    { path: "/dashboard", name: "Dashboard", icon: <DashboardOutlined /> },
    { path: "/queue", name: "Alarm Queue", icon: <UnorderedListOutlined /> },
    { path: "/verify", name: "Verification", icon: <ThunderboltFilled /> },
    { path: "/performance", name: "Model Performance", icon: <ExperimentOutlined /> },
    { path: "/admin", name: "Admin", icon: <SettingOutlined /> },
  ],
};

function Logo() {
  return (
    <div
      style={{
        width: 28,
        height: 28,
        borderRadius: 7,
        background: kodiflyTokens.brandPrimary,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <ApiOutlined style={{ color: "#fff", fontSize: 16 }} />
    </div>
  );
}

function ReviewerControl() {
  const { reviewer, setReviewer } = useReviewer();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(reviewer);

  useEffect(() => setDraft(reviewer), [reviewer]);

  const commit = () => {
    setReviewer(draft);
    setOpen(false);
  };

  const content = (
    <div style={{ width: 220 }}>
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        Your reviewer name is saved with every label you submit.
      </Typography.Text>
      <Input
        autoFocus
        placeholder="e.g. gabriel"
        value={draft}
        maxLength={40}
        onChange={(e) => setDraft(e.target.value)}
        onPressEnter={commit}
        style={{ margin: "8px 0" }}
      />
      <Button type="primary" size="small" block onClick={commit}>
        Save name
      </Button>
    </div>
  );

  return (
    <Popover
      content={content}
      title="Reviewer"
      trigger="click"
      open={open}
      onOpenChange={setOpen}
      placement="bottomRight"
    >
      {reviewer ? (
        <Button type="text" icon={<UserOutlined />}>
          {reviewer}
        </Button>
      ) : (
        <Tag color="warning" icon={<UserOutlined />} style={{ cursor: "pointer", margin: 0 }}>
          Set your name
        </Tag>
      )}
    </Popover>
  );
}

export function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const { dark, toggle } = useThemeMode();

  return (
    <ProConfigProvider dark={dark}>
      <ProLayout
        title="OACS Demo"
        logo={<Logo />}
        layout="side"
        navTheme={dark ? "realDark" : "light"}
        fixSiderbar
        fixedHeader
        siderWidth={kodiflyTokens.siderWidth}
        location={{ pathname: location.pathname }}
        route={menuRoute}
        token={{
          header: { heightLayoutHeader: kodiflyTokens.headerHeight },
          sider: {
            colorMenuBackground: kodiflyTokens.siderBg,
            colorTextMenu: "rgba(255,255,255,0.75)",
            colorTextMenuSelected: kodiflyTokens.menuSelectedText,
            colorTextMenuActive: "#fff",
            colorBgMenuItemSelected: kodiflyTokens.menuSelectedBg,
            colorBgMenuItemHover: "rgba(255,255,255,0.06)",
            colorTextMenuItemHover: "#fff",
          },
        }}
        menuItemRender={(item, dom) => (
          <div onClick={() => item.path && navigate(item.path)}>{dom}</div>
        )}
        menuFooterRender={(props) =>
          props?.collapsed ? null : (
            <div style={{ padding: "0 16px", color: "rgba(255,255,255,0.45)", fontSize: 12 }}>
              <div>Kodifly · OPMS Alarm Review</div>
              <div>minicpm-v-4.6-arc-v1</div>
            </div>
          )
        }
        avatarProps={{
          src: undefined,
          title: "Demo Reviewer",
          size: "small",
          style: { background: kodiflyTokens.brandPrimary },
          children: "DR",
        }}
        actionsRender={() => [
          <ReviewerControl key="reviewer" />,
          <Tooltip key="theme" title={dark ? "Switch to light" : "Switch to dark"}>
            <Button
              type="text"
              icon={dark ? <BulbFilled /> : <BulbOutlined />}
              onClick={toggle}
            />
          </Tooltip>,
        ]}
        headerTitleRender={(logo, title) => (
          <Space>
            {logo}
            <Typography.Text strong style={{ fontSize: 16 }}>
              {title as React.ReactNode}
            </Typography.Text>
          </Space>
        )}
      >
        <Routes>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/queue" element={<AlarmQueue />} />
          <Route path="/verify" element={<Verification />} />
          <Route path="/verify/:id" element={<Verification />} />
          <Route path="/performance" element={<ModelPerformancePage />} />
          <Route path="/admin" element={<AdminPage />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </ProLayout>
    </ProConfigProvider>
  );
}
