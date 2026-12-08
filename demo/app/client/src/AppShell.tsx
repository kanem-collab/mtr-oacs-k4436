import {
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
import { getToken, setToken } from "./api";
import { AdminPage } from "./pages/Admin";
import { LoginPage } from "./pages/Login";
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

function Logo({ collapsed = false, onDark = false }: { collapsed?: boolean; onDark?: boolean }) {
  if (collapsed) {
    return (
      <img
        src="/mtr-mark.png"
        alt="MTR"
        width={32}
        height={32}
        style={{ width: 32, height: 32, objectFit: "contain", display: "block" }}
      />
    );
  }
  return (
    <img
      src={onDark ? "/mtr-logo-ondark.png" : "/mtr-logo.png"}
      alt="MTR"
      width={118}
      height={33}
      style={{ width: 118, height: 33, objectFit: "contain", display: "block" }}
    />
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
  const { setReviewer } = useReviewer();
  const [authed, setAuthed] = useState(() => !!getToken());
  const [collapsed, setCollapsed] = useState(false);

  useEffect(() => {
    const onLogout = () => setAuthed(false);
    window.addEventListener("oacs-unauthorized", onLogout);
    return () => window.removeEventListener("oacs-unauthorized", onLogout);
  }, []);

  if (!authed) {
    return (
      <LoginPage
        onSuccess={(username) => {
          setReviewer(username);
          setAuthed(true);
        }}
      />
    );
  }

  const signOut = () => {
    setToken(null);
    setAuthed(false);
  };

  return (
    <ProConfigProvider dark={dark}>
      <ProLayout
        title="OACS"
        logo={<Logo collapsed={collapsed} onDark />}
        collapsed={collapsed}
        onCollapse={setCollapsed}
        menuHeaderRender={(logo, title) => (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: collapsed ? "center" : "flex-start",
              gap: collapsed ? 0 : 8,
              width: "100%",
              overflow: "hidden",
            }}
          >
            {logo}
            {title ? (
              <span style={{ color: "#ffffff", fontWeight: 600, fontSize: 16, lineHeight: "22px" }}>
                OACS
              </span>
            ) : null}
          </div>
        )}
        logoStyle={{ overflow: "hidden", width: "100%" }}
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
            colorTextMenuTitle: "#fff",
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
          size: 40,
          shape: "circle",
          style: {
            background: kodiflyTokens.brandPrimary,
            flex: "0 0 40px",
            width: 40,
            height: 40,
            borderRadius: "50%",
          },
          children: "DR",
          render: (_props, dom) => (
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>{dom}</div>
          ),
        }}
        actionsRender={() => [
          <Button key="signout" type="text" onClick={signOut} style={{ color: "#ffffff" }}>
            Sign out
          </Button>,
          <ReviewerControl key="reviewer" />,
          <Tooltip key="theme" title={dark ? "Switch to light" : "Switch to dark"}>
            <Button
              type="text"
              icon={dark ? <BulbFilled /> : <BulbOutlined />}
              onClick={toggle}
            />
          </Tooltip>,
        ]}
        headerTitleRender={(_logo, title) => (
          <Space>
            <Logo onDark={dark} />
            <Typography.Text strong style={{ fontSize: 16, color: dark ? "#ffffff" : "#1F1F1F" }}>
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
