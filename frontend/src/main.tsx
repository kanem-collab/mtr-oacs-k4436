import { App as AntApp, ConfigProvider } from "antd";
import enUS from "antd/locale/en_US";
import React, { createContext, useContext, useMemo, useState } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { AppShell } from "./AppShell";
import "./styles.css";
import { buildTheme } from "./theme";

interface ThemeCtx {
  dark: boolean;
  toggle: () => void;
}
const ThemeContext = createContext<ThemeCtx>({ dark: false, toggle: () => {} });
export const useThemeMode = () => useContext(ThemeContext);

function Root() {
  const [dark, setDark] = useState(false);
  const ctx = useMemo<ThemeCtx>(() => ({ dark, toggle: () => setDark((d) => !d) }), [dark]);

  return (
    <ThemeContext.Provider value={ctx}>
      <ConfigProvider theme={buildTheme(dark)} locale={enUS}>
        <AntApp>
          <BrowserRouter>
            <AppShell />
          </BrowserRouter>
        </AntApp>
      </ConfigProvider>
    </ThemeContext.Provider>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Root />
  </React.StrictMode>,
);
