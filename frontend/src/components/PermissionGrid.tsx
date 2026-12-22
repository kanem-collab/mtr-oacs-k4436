import { Checkbox, Tooltip, Typography, theme } from "antd";
import type { Permission } from "../access";

/** Where each permission is listed, by the first part of its code ("alarms.view"). */
const GROUPS: { name: string; areas: string[] }[] = [
  { name: "Alarms", areas: ["alarms"] },
  { name: "Dashboards", areas: ["dashboard", "activity"] },
  { name: "Data", areas: ["data"] },
  { name: "AI models", areas: ["ml"] },
  { name: "Administration", areas: ["users", "roles", "systems", "audit"] },
  { name: "Demo", areas: ["demo"] },
];

/** Seeing comes before changing; otherwise in the server's order. */
const viewFirst = (a: Permission, b: Permission) =>
  Number(b.code.endsWith(".view")) - Number(a.code.endsWith(".view"));

const areaOf = (p: Permission) => p.code.split(".", 1)[0];

/** Permissions to tick, by area. Works as a form field. */
export function PermissionGrid({
  permissions,
  own,
  readOnly = false,
  value = [],
  onChange,
}: {
  permissions: Permission[];
  /** The caller's own permissions: they cannot give any others. */
  own: string[];
  readOnly?: boolean;
  value?: string[];
  onChange?: (codes: string[]) => void;
}) {
  const { token } = theme.useToken();
  const known = GROUPS.flatMap((g) => g.areas);
  const groups = [
    ...GROUPS.map((g) => ({ name: g.name, items: permissions.filter((p) => g.areas.includes(areaOf(p))) })),
    { name: "Other", items: permissions.filter((p) => !known.includes(areaOf(p))) },
  ]
    .filter((g) => g.items.length)
    .map((g) => ({ ...g, items: g.items.sort(viewFirst) }));

  const set = (codes: string[], on: boolean) =>
    onChange?.(on ? [...new Set([...value, ...codes])] : value.filter((c) => !codes.includes(c)));

  return (
    <div style={{ border: `1px solid ${token.colorBorderSecondary}`, borderRadius: token.borderRadius }}>
      {groups.map((group, i) => {
        const codes = group.items.map((p) => p.code).filter((c) => own.includes(c));
        const ticked = group.items.filter((p) => value.includes(p.code)).length;
        const all = ticked === group.items.length;
        return (
          <div
            key={group.name}
            role="group"
            aria-label={group.name}
            style={{ padding: "12px 16px", borderTop: i ? `1px solid ${token.colorSplit}` : undefined }}
          >
            <Checkbox
              checked={all}
              indeterminate={ticked > 0 && !all}
              disabled={readOnly || !codes.length}
              onChange={() => set(codes, !codes.every((c) => value.includes(c)))}
            >
              <Typography.Text strong>{group.name}</Typography.Text>
            </Checkbox>
            <div style={{ display: "grid", gap: 6, padding: "8px 0 0 24px" }}>
              {group.items.map((p) => {
                const beyond = !readOnly && !own.includes(p.code);
                return (
                  <Tooltip key={p.code} title={beyond ? "You do not have this permission yourself" : undefined}>
                    <Checkbox
                      checked={value.includes(p.code)}
                      disabled={readOnly || beyond}
                      onChange={(e) => set([p.code], e.target.checked)}
                    >
                      {p.description}
                    </Checkbox>
                  </Tooltip>
                );
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
}
