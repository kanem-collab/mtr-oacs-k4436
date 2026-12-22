import { ConfigProvider } from "antd";
import type { ReactNode } from "react";

/**
 * Greys out every control inside unless `allowed`. antd's componentDisabled reaches its own
 * inputs but gives way to a control's explicit `disabled`; the fieldset covers those.
 */
export function ReadOnly({ allowed, children }: { allowed: boolean; children: ReactNode }) {
  return (
    <ConfigProvider componentDisabled={!allowed}>
      <fieldset disabled={!allowed} style={{ border: 0, margin: 0, padding: 0, minWidth: 0 }}>
        {children}
      </fieldset>
    </ConfigProvider>
  );
}
