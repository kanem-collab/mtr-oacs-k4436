import {
  EllipsisOutlined,
  MoonOutlined,
  SunOutlined,
  AppstoreOutlined,
  TeamOutlined,
  LogoutOutlined,
  DatabaseOutlined,
  RocketOutlined,
  ExperimentOutlined,
  AlertOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { ProConfigProvider, ProLayout } from "@ant-design/pro-components";
import { App, Button, Dropdown, Result, Space, Spin, Tooltip, Typography } from "antd";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useThemeMode } from "./main";
import { MeContext, RefreshMeContext } from "./me";
import { fetchMe, logout, type Me } from "./api";
import { SessionWarning, formatRemaining, useSessionCountdown } from "./components/SessionTimer";
import { ChangePasswordPage } from "./components/ChangePassword";
import { AccountPage } from "./pages/Account";
import { AdminPage } from "./pages/Admin";
import { LoginPage } from "./pages/Login";
import { AlarmQueue } from "./pages/AlarmQueue";
import { Dashboard } from "./pages/Dashboard";
import { ModelPerformancePage } from "./pages/ModelPerformance";
import { RolesPage } from "./pages/Roles";
import { SystemsPage } from "./pages/Systems";
import { ModelTrainingPage } from "./pages/ModelTraining";
import { TrainingDataPage } from "./pages/TrainingData";
import { UsersPage } from "./pages/Users";
import { Verification } from "./pages/Verification";
import { VerificationV5Mockup } from "./pages/VerificationV5Mockup";
import { kodiflyTokens } from "./theme";

interface MenuPage {
  path: string;
  name: string;
  icon?: ReactNode;
  /** The permission the page needs. */
  needs: string;
  /** Left out of the menu; its address still opens it. */
  hidden?: boolean;
  element: ReactNode;
}

/** The side menu, in order of priority: watching and reviewing alarms first, the AI after. */
const PAGES: MenuPage[] = [
  { path: "/dashboard", name: "Dashboard", icon: <AppstoreOutlined />, needs: "dashboard.view", element: <Dashboard /> },
  { path: "/alarm-queue", name: "Alarm Queue", icon: <AlertOutlined />, needs: "alarms.view", element: <AlarmQueue /> },
  {
    path: "/performance",
    name: "Model Performance",
    icon: <ExperimentOutlined />,
    needs: "dashboard.view",
    element: <ModelPerformancePage />,
  },
  {
    path: "/training-data",
    name: "Training Data",
    icon: <DatabaseOutlined />,
    needs: "ml.train",
    element: <TrainingDataPage />,
  },
  {
    path: "/model-training",
    name: "Model Training",
    icon: <RocketOutlined />,
    needs: "ml.train",
    element: <ModelTrainingPage />,
  },
];

/** Under Admin in the side menu. */
const ADMIN_PAGES: MenuPage[] = [
  { path: "/admin/data", name: "Data & Training", needs: "ml.view", element: <AdminPage />, hidden: true },
  { path: "/admin/users", name: "Users", needs: "users.manage", element: <UsersPage /> },
  { path: "/admin/roles", name: "Roles", needs: "roles.manage", element: <RolesPage /> },
  { path: "/admin/systems", name: "Connected Systems", needs: "systems.manage", element: <SystemsPage /> },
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

/** A panel with its left side marked: SpatialSense's icon to collapse and expand the sidebar. */
function PanelLeftIcon({ size }: { size: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="3" y="3" width="18" height="18" rx="2" />
      <path d="M9 3v18" />
    </svg>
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
  roles,
  sessionRemaining,
  dark,
  onAccount,
  onToggleTheme,
  onSignOut,
}: {
  name: string;
  roles: string;
  sessionRemaining: number | null;
  dark: boolean;
  onAccount: () => void;
  onToggleTheme: () => void;
  onSignOut: () => void;
}) {
  const row = (icon: React.ReactNode, label: string, onClick: () => void) => (
    <div
      role="menuitem"
      style={menuRowStyle}
      onMouseEnter={(e) => (e.currentTarget.style.background = "rgba(255,255,255,0.08)")}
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
        background: "#0F2550",
        border: "1px solid rgba(255,255,255,0.12)",
        borderRadius: 12,
        boxShadow: "0 8px 24px rgba(0,0,0,0.5)",
      }}
    >
      <div style={{ padding: "8px 12px 10px", userSelect: "none" }}>
        <div style={{ color: "#fff", fontSize: 14, fontWeight: 600, lineHeight: "20px" }}>{name}</div>
        {roles && <div style={{ whiteSpace: "pre-line", color: "rgba(255,255,255,0.75)", fontSize: 12, lineHeight: "18px" }}>{roles}</div>}
        {sessionRemaining !== null ? (
          <div style={{ color: "rgba(255,255,255,0.5)", fontSize: 12, lineHeight: "18px" }}>
            Session ends in {formatRemaining(sessionRemaining)}
          </div>
        ) : null}
      </div>
      <div style={{ height: 1, background: "rgba(255,255,255,0.1)", margin: "0 4px 6px" }} />
      {row(<UserOutlined />, "My account", onAccount)}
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
  const { message } = App.useApp();
  // undefined while the existing session is checked on load; null when signed out.
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [collapsed, setCollapsed] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [openGroups, setOpenGroups] = useState<string[]>(["/admin"]);

  useEffect(() => {
    fetchMe()
      .then(setMe)
      .catch(() => setMe(null));
  }, []);

  const refreshMe = useCallback(() => void fetchMe().then(setMe, () => undefined), []);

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
    return <LoginPage onSuccess={setMe} />;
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

  const openAccount = () => {
    setMenuOpen(false);
    navigate("/account");
  };

  const passwordChanged = (updated: Me) => {
    setMe(updated);
    message.success("Password changed");
  };

  if (me.user.must_change_password) {
    return <ChangePasswordPage onChanged={passwordChanged} onSignOut={() => void signOut()} />;
  }

  const allowed = (page: MenuPage) => me.permissions.includes(page.needs);
  const adminPages = ADMIN_PAGES.filter(allowed);
  const adminMenu = adminPages.filter((page) => !page.hidden);
  const pages = [...PAGES.filter(allowed), ...adminPages];
  const entry = ({ path, name, icon }: MenuPage) => ({ path, name, icon });
  const menu = [
    ...PAGES.filter(allowed).map(entry),
    ...(adminMenu.length
      ? [{ path: "/admin", name: "Admin", icon: <TeamOutlined />, routes: adminMenu.map(entry) }]
      : []),
  ];
  const name = me.user.display_name;
  const lineNames = me.lines.map((code) => code.toUpperCase()).join(", ");
  const roleNames = me.roles.map((role) => role.name).join("\n");

  if (pages.length === 0) {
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
    <RefreshMeContext.Provider value={refreshMe}>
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
          // As in SpatialSense: one panel icon collapses the sidebar, and expands it again.
          const panelBtn = (
            <Tooltip key="panel" title="Collapse sidebar" placement="bottom">
              <button
                type="button"
                className="oacs-collapse"
                aria-label="Collapse sidebar"
                onClick={() => setCollapsed(true)}
              >
                <PanelLeftIcon size={15} />
              </button>
            </Tooltip>
          );
          if (collapsed) {
            return (
              <div style={{ display: "flex", justifyContent: "center", width: "100%" }}>
                {/* The logo gives way to the expand button on hover or keyboard focus. */}
                <span className="oacs-brand">
                  <span className="oacs-brand-mark" aria-hidden="true">
                    {logo}
                  </span>
                  <span className="oacs-brand-toggle">
                    <Tooltip title="Expand sidebar" placement="right">
                      <button
                        type="button"
                        className="oacs-brand-btn"
                        aria-label="Expand sidebar"
                        onClick={() => setCollapsed(false)}
                      >
                        <PanelLeftIcon size={17} />
                      </button>
                    </Tooltip>
                  </span>
                </span>
              </div>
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
        // ProLayout's own openKeys fold every group on navigation. Collapsed, groups are pop-ups.
        menuProps={collapsed ? undefined : { openKeys: openGroups, onOpenChange: setOpenGroups }}
        token={{
          header: { heightLayoutHeader: kodiflyTokens.headerHeight },
          sider: {
            colorMenuBackground: kodiflyTokens.siderBg,
            colorTextMenu: "rgba(255,255,255,0.75)",
            colorTextMenuSelected: kodiflyTokens.menuSelectedText,
            colorTextMenuActive: "#fff",
            colorBgMenuItemSelected: kodiflyTokens.menuSelectedBg,
            colorBgMenuItemHover: "rgba(255,255,255,0.08)",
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
                    name={name}
                    roles={roleNames}
                    sessionRemaining={remaining}
                    dark={dark}
                    onAccount={openAccount}
                    onToggleTheme={toggle}
                    onSignOut={signOut}
                  />
                )}
              >
                <span
                  role="button"
                  aria-label="Account menu"
                  style={{
                    background: "#1677FF",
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
                  {name.slice(0, 1).toUpperCase()}
                </span>
              </Dropdown>
            </div>
          ) : (
            <div style={{ margin: "0 12px", display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ borderTop: "1px solid rgba(255,255,255,0.1)" }} />
              <Dropdown
                trigger={["click"]}
                placement="topLeft"
                open={menuOpen}
                onOpenChange={setMenuOpen}
                dropdownRender={() => (
                  <UserMenu
                    name={name}
                    roles={roleNames}
                    sessionRemaining={remaining}
                    dark={dark}
                    onAccount={openAccount}
                    onToggleTheme={toggle}
                    onSignOut={signOut}
                  />
                )}
              >
                <div
                  role="button"
                  style={{ display: "flex", alignItems: "center", gap: 12, minWidth: 0, cursor: "pointer", padding: 8, marginBottom: 8, borderRadius: 10, background: "rgba(255,255,255,0.08)" }}
                >
                  <span
                    style={{
                      background: "#1677FF",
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
                    {name.slice(0, 1).toUpperCase()}
                  </span>
                  <div style={{ flex: "1 1 auto", minWidth: 0, display: "flex", flexDirection: "column" }}>
                    <Typography.Text ellipsis style={{ color: "#fff", fontSize: 14, fontWeight: 600, lineHeight: "20px" }}>
                      {name}
                    </Typography.Text>
                    {/* The lines the user covers; their roles are in the menu and on the Account page. */}
                    {lineNames && (
                      <Typography.Text ellipsis style={{ color: "rgba(255,255,255,0.5)", fontSize: 12, lineHeight: "18px" }}>
                        {lineNames}
                      </Typography.Text>
                    )}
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
          <Route path="/" element={<Navigate to={pages[0].path} replace />} />
          {pages.map((page) => (
            <Route key={page.path} path={page.path} element={page.element} />
          ))}
          {/* Old addresses, kept so existing links and bookmarks still work. */}
          <Route path="/queue" element={<Navigate to="/alarm-queue" replace />} />
          <Route path="/admin/training" element={<Navigate to="/training-data" replace />} />
          <Route path="/trends" element={<Navigate to="/dashboard" replace />} />
          <Route path="/verify-mockup" element={<VerificationV5Mockup />} />
          <Route path="/verify" element={<Verification />} />
          <Route path="/verify/:id" element={<Verification />} />
          {/* Admin's own address opens its first page in the menu. */}
          {adminMenu.length > 0 && <Route path="/admin" element={<Navigate to={adminMenu[0].path} replace />} />}
          <Route path="/account" element={<AccountPage onChanged={passwordChanged} />} />
          <Route path="*" element={<Navigate to={pages[0].path} replace />} />
        </Routes>
      </ProLayout>
      <SessionWarning
        remaining={remaining}
        atMaximum={atMaximum}
        onStay={() => void staySignedIn()}
        onSignOut={() => void signOut()}
      />
    </ProConfigProvider>
    </RefreshMeContext.Provider>
    </MeContext.Provider>
  );
}
