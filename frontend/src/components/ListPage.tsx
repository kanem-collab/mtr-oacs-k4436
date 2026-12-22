import { PageContainer } from "@ant-design/pro-components";
import { Button, ConfigProvider, theme } from "antd";
import type { ReactNode } from "react";
import { useThemeMode } from "../main";
import "../pages/alarmQueue.css";

/** Page title, a line of text and the page's tools, as on the Alarm Queue. */
export function PageHead({ title, lede, extra }: { title: string; lede: ReactNode; extra?: ReactNode }) {
  const { token } = theme.useToken();
  return (
    <div className="aq-head">
      <div style={{ minWidth: 0 }}>
        <h1 className="aq-title" style={{ color: token.colorText }}>
          {title}
        </h1>
        <p className="aq-lede" style={{ color: token.colorTextSecondary }}>
          {lede}
        </p>
      </div>
      {extra}
    </div>
  );
}

/** A page that is one list: its head, an optional filter bar, and a table. */
export function ListPage({
  title,
  lede,
  extra,
  filters,
  error,
  onRetry,
  children,
}: {
  title: string;
  lede: ReactNode;
  extra?: ReactNode;
  filters?: ReactNode;
  error: string | null;
  onRetry: () => void;
  children: ReactNode;
}) {
  const { token } = theme.useToken();
  const { dark } = useThemeMode();
  return (
    <PageContainer pageHeaderRender={false}>
      <PageHead title={title} lede={lede} extra={extra} />
      <div
        className={`aq-surface${dark ? " aq-dark" : ""}`}
        style={{ background: token.colorBgContainer, borderColor: token.colorBorderSecondary }}
      >
        {filters && <div className="aq-filterbar">{filters}</div>}
        {error && (
          <div
            role="alert"
            className="aq-error-row"
            style={{ color: token.colorError, borderColor: token.colorSplit }}
          >
            {error}
            <Button size="small" onClick={onRetry}>
              Try again
            </Button>
          </div>
        )}
        <ConfigProvider
          theme={{
            components: {
              Table: {
                headerBg: token.colorBgContainer,
                headerColor: token.colorTextTertiary,
                headerSplitColor: "transparent",
                borderColor: token.colorSplit,
                rowHoverBg: token.colorFillQuaternary,
                cellPaddingBlock: 12,
                cellPaddingInline: 16,
                headerBorderRadius: 0,
                fontSize: 13,
              },
            },
          }}
        >
          {children}
        </ConfigProvider>
      </div>
    </PageContainer>
  );
}

/** A status: a coloured dot and its name. */
export function StatusDot({ color, children }: { color: string; children: ReactNode }) {
  return (
    <span className="aq-dot-text">
      <span className="aq-dot" style={{ background: color }} />
      {children}
    </span>
  );
}
