import { App as AntApp, ConfigProvider } from "antd";
import enUS from "antd/locale/en_US";
import React, { createContext, useContext, useEffect, useMemo, useState } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { AppShell } from "./AppShell";
import "./styles.css";
import { buildTheme, kodiflyTokens } from "./theme";

interface ThemeCtx {
  dark: boolean;
  toggle: () => void;
}
const ThemeContext = createContext<ThemeCtx>({ dark: false, toggle: () => {} });
export const useThemeMode = () => useContext(ThemeContext);

const THEME_KEY = "oacs.theme";

/** The mode chosen last time in this browser; light if none, or if storage is unavailable. */
function savedDark(): boolean {
  try {
    return window.localStorage.getItem(THEME_KEY) === "dark";
  } catch {
    return false;
  }
}

/**
 * Switch light/dark with every transition paused for a moment, so the whole page changes at once.
 * Otherwise the menu and buttons fade over 0.2-0.3s while the cards switch instantly.
 */
function switchTheme(setDark: React.Dispatch<React.SetStateAction<boolean>>) {
  const root = document.documentElement;
  root.classList.add("theme-switching");
  setDark((d) => !d);
  requestAnimationFrame(() => requestAnimationFrame(() => root.classList.remove("theme-switching")));
}

function Root() {
  const [dark, setDark] = useState(savedDark);
  useEffect(() => {
    try {
      window.localStorage.setItem(THEME_KEY, dark ? "dark" : "light");
    } catch {
      // Private browsing can refuse storage: the mode then lasts until the page reloads.
    }
  }, [dark]);
  const ctx = useMemo<ThemeCtx>(() => ({ dark, toggle: () => switchTheme(setDark) }), [dark]);

  // The page behind the app (overscroll, scrollbars, native controls) follows the theme too.
  useEffect(() => {
    const root = document.documentElement;
    root.style.colorScheme = dark ? "dark" : "light";
    document.body.style.background = dark ? kodiflyTokens.layoutBgDark : kodiflyTokens.layoutBgLight;
  }, [dark]);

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
