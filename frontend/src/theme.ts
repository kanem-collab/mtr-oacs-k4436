import { theme as antdTheme, type ThemeConfig } from "antd";

/**
 * Mirror of the Kodifly @kodifly/design-tokens theme config so the OACS demo
 * shares the same brand colors, typography, spacing and radius as Spatial
 * Sense / Spatial Eye even though it lives outside the monorepo.
 */
export const kodiflyTokens = {
  brandPrimary: "#1677FF",
  layoutBgLight: "#F0F5FF",
  layoutBgDark: "#1C1C1C",
  siderBg: "#0B1B3A",
  menuSelectedText: "#FFFFFF",
  menuSelectedBg: "rgba(255,255,255,0.1)",
  cardBorder: "#F0F0F0",
  fontFamily:
    "'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
  radius: 8,
  headerHeight: 64,
  siderWidth: 240,
  mutedText: "#666",
  spacing: { xs: 4, sm: 8, md: 16, lg: 24, xl: 32 },
} as const;

export function buildTheme(dark: boolean): ThemeConfig {
  return {
    algorithm: dark ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
    token: {
      colorPrimary: kodiflyTokens.brandPrimary,
      borderRadius: kodiflyTokens.radius,
      fontFamily: kodiflyTokens.fontFamily,
      colorBgLayout: dark ? kodiflyTokens.layoutBgDark : kodiflyTokens.layoutBgLight,
      // In dark mode, lift cards off the page (#1C1C1C) to match the stat cards.
      ...(dark ? { colorBgContainer: "#262626" } : {}),
    },
    components: {
      Card: {
        borderRadiusLG: kodiflyTokens.radius,
        colorBorderSecondary: dark ? "#383838" : kodiflyTokens.cardBorder,
      },
      Layout: {
        headerHeight: kodiflyTokens.headerHeight,
      },
      Table: {
        borderRadius: kodiflyTokens.radius,
        headerBg: dark ? "#2A2A2A" : "#FAFBFF",
      },
    },
  };
}

// Brand palette for charts (kept consistent with antd defaults + brand blue).
export const chartColors = [
  "#1677FF",
  "#52C41A",
  "#FAAD14",
  "#FF4D4F",
  "#722ED1",
  "#13C2C2",
  "#EB2F96",
  "#FA8C16",
];
