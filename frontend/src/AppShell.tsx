import {
  EllipsisOutlined,
  LayoutOutlined,
  MoonOutlined,
  SunOutlined,
  AppstoreOutlined,
  LineChartOutlined,
  LockOutlined,
  LogoutOutlined,
  SettingOutlined,
  AlertOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { ProConfigProvider, ProLayout } from "@ant-design/pro-components";
import { App, Button, Dropdown, Input, Modal, Result, Space, Spin, Tooltip, Typography } from "antd";
import { useCallback, useEffect, useState } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useReviewer, useThemeMode } from "./main";
import { MeContext } from "./me";
import { SSO_STARTED_KEY, fetchMe, logout, type Me } from "./api";
import { SessionWarning, formatRemaining, useSessionCountdown } from "./components/SessionTimer";
import { ChangePasswordModal, ChangePasswordPage } from "./components/ChangePassword";
import { AdminPage } from "./pages/Admin";
import { LoginPage } from "./pages/Login";
import { AlarmQueue } from "./pages/AlarmQueue";
import { Dashboard } from "./pages/Dashboard";
import { ModelPerformancePage } from "./pages/ModelPerformance";
import { Verification } from "./pages/Verification";
import { VerificationV5Mockup } from "./pages/VerificationV5Mockup";
import { kodiflyTokens } from "./theme";

/** The side menu; each page needs a permission. */
const MENU = [
  { path: "/dashboard", name: "Dashboard", icon: <AppstoreOutlined />, needs: "dashboard.view" },
  { path: "/alarm-queue", name: "Alarm Queue", icon: <AlertOutlined />, needs: "alarms.view" },
  { path: "/performance", name: "Model Performance", icon: <LineChartOutlined />, needs: "dashboard.view" },
  { path: "/admin", name: "Admin", icon: <SettingOutlined />, needs: "ml.view" },
];

function Logo({ collapsed = false, onDark = false, width = 118 }: { collapsed?: boolean; onDark?: boolean; width?: number }) {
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
      width={width}
      height={Math.round((width * 33) / 118)}
      style={{ width, height: Math.round((width * 33) / 118), objectFit: "contain", display: "block" }}
    />
  );
}

function ProfileModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { reviewer, setReviewer } = useReviewer();
  const [draft, setDraft] = useState(reviewer.slice(0, 20));

  useEffect(() => {
    if (open) setDraft(reviewer.slice(0, 20));
  }, [open, reviewer]);

  const name = draft.trim();

  const commit = () => {
    if (!name) return;
    setReviewer(name);
    onClose();
  };

  return (
    <Modal
      title="Profile settings"
      open={open}
      onOk={commit}
      onCancel={onClose}
      okText="Save changes"
      okButtonProps={{ disabled: !name }}
      width={448}
      centered
      destroyOnClose
      styles={{
        content: { borderRadius: 16, padding: "22px 24px" },
        header: { paddingBottom: 14, marginBottom: 0, borderBottom: "1px solid rgba(128,128,128,0.18)" },
        body: { padding: "18px 0 26px" },
        footer: { marginTop: 0 },
      }}
    >
      <Typography.Text style={{ display: "block", marginBottom: 14, fontSize: 14, whiteSpace: "nowrap", opacity: 0.65 }}>
        Your reviewer name is saved with every label you submit.
      </Typography.Text>
      <Input
        autoFocus
        size="large"
        prefix={<UserOutlined style={{ color: kodiflyTokens.brandPrimary, marginRight: 4 }} />}
        placeholder="e.g. gabriel"
        value={draft}
        maxLength={20}
        showCount
        onChange={(e) => setDraft(e.target.value)}
        onPressEnter={commit}
      />
    </Modal>
  );
}

const menuRowStyle: React.CSSProperties = {
  display: "flex",
  alignItems: "center",
  gap: 12,
  padding: "9px 12px",
  borderRadius: 6,
  color: "rgba(255,255,255,0.88)",
  fontSize: 14,
  cursor: "pointer",
};

function UserMenu({
  name,
  sessionRemaining,
  dark,
  onProfile,
  onChangePassword,
  onToggleTheme,
  onSignOut,
}: {
  name: string;
  sessionRemaining: number | null;
  dark: boolean;
  onProfile: () => void;
  onChangePassword: () => void;
  onToggleTheme: () => void;
  onSignOut: () => void;
}) {
  const row = (icon: React.ReactNode, label: string, onClick: () => void) => (
    <div
      role="menuitem"
      style={menuRowStyle}
      onMouseEnter={(e) => (e.currentTarget.style.background = "rgba(255,255,255,0.06)")}
      onMouseLeave={(e) => (e.currentTarget.style.background = "transparent")}
      onClick={onClick}
    >
      <span style={{ fontSize: 16, display: "inline-flex" }}>{icon}</span>
      {label}
    </div>
  );
  return (
    <div
      style={{
        width: 204,
        padding: 6,
        background: "#262626",
        border: "1px solid rgba(255,255,255,0.08)",
        borderRadius: 12,
        boxShadow: "0 8px 24px rgba(0,0,0,0.5)",
      }}
    >
      <div style={{ padding: "8px 12px 10px", userSelect: "none" }}>
        <div style={{ color: "#fff", fontSize: 14, fontWeight: 600, lineHeight: "20px" }}>{name}</div>
        {sessionRemaining !== null ? (
          <div style={{ color: "rgba(255,255,255,0.5)", fontSize: 12, lineHeight: "18px" }}>
            Session ends in {formatRemaining(sessionRemaining)}
          </div>
        ) : null}
      </div>
      <div style={{ height: 1, background: "rgba(255,255,255,0.1)", margin: "0 4px 6px" }} />
      <div style={{ padding: "6px 12px 8px", color: "rgba(255,255,255,0.5)", fontSize: 13, lineHeight: "18px", whiteSpace: "normal", wordBreak: "break-word" }}>
        <div>Kodifly</div>
        <div>minicpm-v-4.6-arc-v1</div>
      </div>
      <div style={{ height: 1, background: "rgba(255,255,255,0.1)", margin: "0 4px 6px" }} />
      {row(<UserOutlined />, "Profile settings", onProfile)}
      {row(<LockOutlined />, "Change password", onChangePassword)}
      {row(dark ? <SunOutlined /> : <MoonOutlined />, dark ? "Light mode" : "Dark mode", onToggleTheme)}
      <div style={{ height: 1, background: "rgba(255,255,255,0.1)", margin: "6px 4px" }} />
      {row(<LogoutOutlined />, "Sign out", onSignOut)}
    </div>
  );
}

export function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const { dark, toggle } = useThemeMode();
  const { reviewer, setReviewer } = useReviewer();
  const { message } = App.useApp();
  // undefined while the existing session is checked on load; null when signed out.
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [collapsed, setCollapsed] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [passwordOpen, setPasswordOpen] = useState(false);

  useEffect(() => {
    fetchMe()
      .then((current) => {
        // Back from single sign-on: as after the password form, verdicts are now this
        // person's, not those of whoever used this browser last.
        if (current && sessionStorage.getItem(SSO_STARTED_KEY)) {
          sessionStorage.removeItem(SSO_STARTED_KEY);
          setReviewer(current.user.username);
        }
        setMe(current);
      })
      .catch(() => setMe(null));
  }, []);

  const sessionEnded = useCallback(() => {
    setMe((current) => {
      if (current) message.info("Your session has ended. Sign in again to continue.");
      return null;
    });
  }, [message]);

  useEffect(() => {
    window.addEventListener("oacs-unauthorized", sessionEnded);
    return () => window.removeEventListener("oacs-unauthorized", sessionEnded);
  }, [sessionEnded]);

  const { remaining, atMaximum, staySignedIn } = useSessionCountdown(
    me?.session ?? null,
    setMe,
    sessionEnded,
  );

  if (me === undefined) {
    return (
      <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center" }}>
        <Spin size="large" />
      </div>
    );
  }

  if (me === null) {
    return (
      <LoginPage
        onSuccess={(signedIn) => {
          setReviewer(signedIn.user.username);
          setMe(signedIn);
        }}
      />
    );
  }

  const signOut = async () => {
    setMenuOpen(false);
    try {
      await logout();
    } catch {
      message.warning("Could not reach the server to end the session; it will time out on its own.");
    }
    setMe(null);
  };

  const passwordChanged = (updated: Me) => {
    setMe(updated);
    setPasswordOpen(false);
    message.success("Password changed");
  };

  if (me.user.must_change_password) {
    return <ChangePasswordPage onChanged={passwordChanged} onSignOut={() => void signOut()} />;
  }

  const menu = MENU.filter((item) => me.permissions.includes(item.needs));
  const roleNames = me.roles.map((role) => role.name).join(", ");
  const lineNames = me.lines.map((code) => code.toUpperCase()).join(", ");

  if (menu.length === 0) {
    return (
      <Result
        status="403"
        title="No access yet"
        subTitle="Your account has no role that opens a page. Ask an administrator to give you one."
        extra={<Button onClick={() => void signOut()}>Sign out</Button>}
      />
    );
  }

  return (
    <MeContext.Provider value={me}>
    <ProConfigProvider dark={dark}>
      <ProLayout
        title="OACS"
        logo={<Logo collapsed={collapsed} onDark width={68} />}
        collapsed={collapsed}
        onCollapse={setCollapsed}
        menuHeaderRender={(logo, title) => {
          const iconBtn = (key: string, label: string, icon: React.ReactNode, onClick: () => void) => (
            <Button
              key={key}
              type="text"
              aria-label={label}
              icon={icon}
              onClick={onClick}
              size="small"
              style={{ color: "rgba(255,255,255,0.65)", flex: "none", width: 24, height: 24, minWidth: 24, padding: 0, fontSize: 14 }}
            />
          );
          const panelBtn = iconBtn(
            "panel",
            collapsed ? "Show sidebar" : "Hide sidebar",
            <LayoutOutlined />,
            () => setCollapsed(!collapsed),
          );
          if (collapsed) {
            return (
              <Tooltip title="Expand sidebar" placement="right">
                <div
                  role="button"
                  aria-label="Expand sidebar"
                  onClick={() => setCollapsed(false)}
                  style={{ display: "flex", justifyContent: "center", width: "100%", cursor: "pointer" }}
                >
                  {logo}
                </div>
              </Tooltip>
            );
          }
          return (
            <div style={{ display: "flex", alignItems: "center", gap: 6, width: "100%", overflow: "hidden" }}>
              {logo}
              {title ? (
                <>
                  <span
                    style={{
                      color: "rgba(255,255,255,0.85)",
                      fontWeight: 600,
                      fontSize: 11,
                      letterSpacing: 0.8,
                      lineHeight: "16px",
                    }}
                  >
                    OACS
                  </span>
                </>
              ) : null}
              <span style={{ flex: 1 }} />
              {iconBtn(
                "theme",
                dark ? "Switch to light mode" : "Switch to dark mode",
                dark ? <SunOutlined /> : <MoonOutlined />,
                toggle,
              )}
              {panelBtn}
            </div>
          );
        }}
        logoStyle={{ overflow: "hidden", width: "100%" }}
        layout="side"
        navTheme={dark ? "realDark" : "light"}
        fixSiderbar
        fixedHeader
        siderWidth={kodiflyTokens.siderWidth}
        collapsedButtonRender={false}
        location={{ pathname: location.pathname }}
        route={{ path: "/", routes: menu }}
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
            colorMenuItemDivider: "rgba(255,255,255,0.08)",
          },
        }}
        menuItemRender={(item, dom) => (
          <div onClick={() => item.path && navigate(item.path)}>{dom}</div>
        )}
        menuFooterRender={(props) =>
          props?.collapsed ? (
            <div style={{ display: "flex", justifyContent: "center", padding: "0 0 8px" }}>
              <Dropdown
                trigger={["click"]}
                placement="top"
                open={menuOpen}
                onOpenChange={setMenuOpen}
                dropdownRender={() => (
                  <UserMenu
                    name={reviewer || "Reviewer"}
                    sessionRemaining={remaining}
                    dark={dark}
                    onProfile={() => setProfileOpen(true)}
                    onChangePassword={() => {
                      setMenuOpen(false);
                      setPasswordOpen(true);
                    }}
                    onToggleTheme={toggle}
                    onSignOut={signOut}
                  />
                )}
              >
                <span
                  role="button"
                  aria-label="Account menu"
                  style={{
                    background: "#4a4a4a",
                    color: "#fff",
                    width: 36,
                    height: 36,
                    borderRadius: "50%",
                    display: "inline-flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontSize: 15,
                    fontWeight: 500,
                    cursor: "pointer",
                  }}
                >
                  {(reviewer || "R").slice(0, 1).toUpperCase()}
                </span>
              </Dropdown>
            </div>
          ) : (
            <div style={{ margin: "0 12px", display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ borderTop: "1px solid rgba(255,255,255,0.08)" }} />
              <Dropdown
                trigger={["click"]}
                placement="topLeft"
                open={menuOpen}
                onOpenChange={setMenuOpen}
                dropdownRender={() => (
                  <UserMenu
                    name={reviewer || "Reviewer"}
                    sessionRemaining={remaining}
                    dark={dark}
                    onProfile={() => setProfileOpen(true)}
                    onChangePassword={() => {
                      setMenuOpen(false);
                      setPasswordOpen(true);
                    }}
                    onToggleTheme={toggle}
                    onSignOut={signOut}
                  />
                )}
              >
                <div
                  role="button"
                  style={{ display: "flex", alignItems: "center", gap: 12, minWidth: 0, cursor: "pointer", padding: 8, marginBottom: 8, borderRadius: 10, background: "rgba(255,255,255,0.06)" }}
                >
                  <span
                    style={{
                      background: "#4a4a4a",
                      color: "#fff",
                      width: 38,
                      height: 38,
                      borderRadius: "50%",
                      display: "inline-flex",
                      alignItems: "center",
                      justifyContent: "center",
                      fontSize: 16,
                      fontWeight: 500,
                      flex: "none",
                    }}
                  >
                    {(reviewer || "R").slice(0, 1).toUpperCase()}
                  </span>
                  <div style={{ flex: "1 1 auto", minWidth: 0, display: "flex", flexDirection: "column" }}>
                    <Typography.Text ellipsis style={{ color: "#fff", fontSize: 14, fontWeight: 600, lineHeight: "20px" }}>
                      {reviewer || "Reviewer"}
                    </Typography.Text>
                    <Typography.Text ellipsis style={{ color: "rgba(255,255,255,0.5)", fontSize: 12, lineHeight: "18px" }}>
                      {[roleNames, lineNames].filter(Boolean).join(" · ")}
                    </Typography.Text>
                  </div>
                  <EllipsisOutlined rotate={90} style={{ color: "rgba(255,255,255,0.6)", fontSize: 18, flex: "none" }} />
                </div>
              </Dropdown>
            </div>
          )
        }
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
          <Route path="/" element={<Navigate to={menu[0].path} replace />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/alarm-queue" element={<AlarmQueue />} />
          {/* Old address, kept so existing links and bookmarks still work. */}
          <Route path="/queue" element={<Navigate to="/alarm-queue" replace />} />
          <Route path="/verify-mockup" element={<VerificationV5Mockup />} />
          <Route path="/verify" element={<Verification />} />
          <Route path="/verify/:id" element={<Verification />} />
          <Route path="/performance" element={<ModelPerformancePage />} />
          {me.permissions.includes("ml.view") && <Route path="/admin" element={<AdminPage />} />}
          <Route path="*" element={<Navigate to={menu[0].path} replace />} />
        </Routes>
      </ProLayout>
      <ProfileModal open={profileOpen} onClose={() => setProfileOpen(false)} />
      <ChangePasswordModal
        open={passwordOpen}
        onClose={() => setPasswordOpen(false)}
        onChanged={passwordChanged}
      />
      <SessionWarning
        remaining={remaining}
        atMaximum={atMaximum}
        onStay={() => void staySignedIn()}
        onSignOut={() => void signOut()}
      />
    </ProConfigProvider>
    </MeContext.Provider>
  );
}
