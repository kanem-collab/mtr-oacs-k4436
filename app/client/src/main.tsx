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

interface ReviewerCtx {
  reviewer: string;
  setReviewer: (name: string) => void;
}
const REVIEWER_KEY = "oacs.reviewer";
const ReviewerContext = createContext<ReviewerCtx>({
  reviewer: "",
  setReviewer: () => {},
});
export const useReviewer = () => useContext(ReviewerContext);

function Root() {
  const [dark, setDark] = useState(false);
  const ctx = useMemo<ThemeCtx>(() => ({ dark, toggle: () => setDark((d) => !d) }), [dark]);

  const [reviewer, setReviewerState] = useState<string>(
    () => localStorage.getItem(REVIEWER_KEY) ?? "",
  );
  const reviewerCtx = useMemo<ReviewerCtx>(
    () => ({
      reviewer,
      setReviewer: (name: string) => {
        const trimmed = name.trim();
        setReviewerState(trimmed);
        if (trimmed) localStorage.setItem(REVIEWER_KEY, trimmed);
        else localStorage.removeItem(REVIEWER_KEY);
      },
    }),
    [reviewer],
  );

  return (
    <ThemeContext.Provider value={ctx}>
      <ReviewerContext.Provider value={reviewerCtx}>
        <ConfigProvider theme={buildTheme(dark)} locale={enUS}>
          <AntApp>
            <BrowserRouter>
              <AppShell />
            </BrowserRouter>
          </AntApp>
        </ConfigProvider>
      </ReviewerContext.Provider>
    </ThemeContext.Provider>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Root />
  </React.StrictMode>,
);
