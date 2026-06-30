import { Skeleton } from "antd";
import type { ReactNode } from "react";
import { useThemeMode } from "../main";

interface Props {
  label: string;
  value: ReactNode;
  icon?: ReactNode;
  suffix?: ReactNode;
  loading?: boolean;
  accent?: string;
}

export function StatCard({ label, value, icon, suffix, loading, accent }: Props) {
  const { dark } = useThemeMode();
  return (
    <div
      className="kdf-stat-card"
      style={{
        background: dark ? "#1F1F1F" : "#fff",
        borderColor: dark ? "#303030" : "#F0F0F0",
        display: "flex",
        alignItems: "flex-start",
        justifyContent: "space-between",
        gap: 12,
      }}
    >
      <div style={{ flex: 1, minWidth: 0 }}>
        <div className="kdf-stat-label">{label}</div>
        {loading ? (
          <Skeleton.Button active size="large" style={{ width: 90 }} />
        ) : (
          <div className="kdf-stat-value" style={{ color: accent }}>
            {value}
            {suffix ? (
              <span style={{ fontSize: 14, fontWeight: 500, marginLeft: 6, color: "#8c8c8c" }}>
                {suffix}
              </span>
            ) : null}
          </div>
        )}
      </div>
      {icon ? (
        <div
          className="kdf-stat-icon"
          style={
            dark ? { background: "#111d2c", color: "#3c89e8" } : undefined
          }
        >
          {icon}
        </div>
      ) : null}
    </div>
  );
}
