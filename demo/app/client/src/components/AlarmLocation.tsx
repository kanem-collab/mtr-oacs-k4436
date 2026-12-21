import { EnvironmentOutlined, InfoCircleOutlined } from "@ant-design/icons";
import { Card, Descriptions, Tag, Tooltip, Typography } from "antd";
import type { AlarmGrade, AlarmLocation, TrackDirection } from "../api";

const DASH = <Typography.Text type="secondary">—</Typography.Text>;

/** Chainage is looked up from MTR's mapping table, which may not have been supplied yet. */
export const CHAINAGE_NOTE =
  "Chainage depends on the Equipment and Landmark Mapping Table from MTR and may not be available until that data is provided.";

export function trackLabel(d: TrackDirection | null | undefined): string | null {
  if (d === "up") return "Up";
  if (d === "down") return "Down";
  return null;
}

export const GRADE_LABEL: Record<AlarmGrade, string> = {
  critical: "Level 1 (critical)",
  serious: "Level 2 (serious)",
  general: "Level 3 (general)",
  normal: "Normal",
};

export const GRADE_COLOR: Record<AlarmGrade, string> = {
  critical: "magenta",
  serious: "red",
  general: "gold",
  normal: "default",
};

export function fmtKm(km: number | null | undefined): string | null {
  return km == null ? null : `${km.toFixed(3)} km`;
}

/** "Tai Po Market (TAP) → University (UNI)", or the section when there is no next station. */
export function StationCell({ loc }: { loc: AlarmLocation | null | undefined }) {
  if (!loc?.station_label) return DASH;
  const to = loc.next_station_label ?? loc.section;
  return (
    <Tooltip title={[loc.station, loc.next_station ?? loc.section].filter(Boolean).join(" → ")}>
      <span>
        <Typography.Text>{loc.station_label}</Typography.Text>
        {to && (
          <Typography.Text type="secondary" style={{ display: "block", fontSize: 12 }}>
            → {to}
          </Typography.Text>
        )}
      </span>
    </Tooltip>
  );
}

export function ChainageCell({ loc }: { loc: AlarmLocation | null | undefined }) {
  if (loc?.chainage_km != null) return <Typography.Text>{loc.chainage_km.toFixed(3)}</Typography.Text>;
  if (loc?.distance_from_station_km != null) {
    return (
      <Tooltip title={`Distance from the last station. ${CHAINAGE_NOTE}`}>
        <Typography.Text type="secondary">+{loc.distance_from_station_km.toFixed(3)} km</Typography.Text>
      </Tooltip>
    );
  }
  return DASH;
}

/** Alarm details card for the verification page: OPMS fields plus where it happened. */
export function AlarmLocationCard({ loc }: { loc: AlarmLocation | null | undefined }) {
  const v = (x: React.ReactNode | null | undefined) => (x == null || x === "" ? DASH : x);
  const fault =
    loc?.fault_value != null
      ? `${loc.fault_value}${loc.unit ? ` ${loc.unit}` : ""}`
      : null;
  return (
    <Card
      size="small"
      title={
        <span>
          <EnvironmentOutlined /> Alarm details
        </span>
      }
      style={{ marginBottom: 12 }}
    >
      {!loc ? (
        <Typography.Text type="secondary">No OPMS details recorded for this alarm.</Typography.Text>
      ) : (
        <Descriptions
          size="small"
          column={1}
          colon={false}
          labelStyle={{ width: 110 }}
          contentStyle={{ fontWeight: 500 }}
        >
          <Descriptions.Item label="Line">{v(loc.line_name)}</Descriptions.Item>
          <Descriptions.Item label="Train ID">{v(loc.train)}</Descriptions.Item>
          <Descriptions.Item label="Fault Type">
            {loc.fault_type_name ? (
              <Tooltip title={loc.fault_type ?? undefined}>
                <span>
                  {loc.fault_type_name}
                  {loc.fault_item && (
                    <Typography.Text type="secondary" style={{ fontWeight: 400 }}>
                      {" "}
                      · {loc.fault_item}
                    </Typography.Text>
                  )}
                </span>
              </Tooltip>
            ) : (
              DASH
            )}
          </Descriptions.Item>
          <Descriptions.Item label="Fault Value">{v(fault)}</Descriptions.Item>
          <Descriptions.Item label="Grade">
            {loc.grade ? (
              <Tag color={GRADE_COLOR[loc.grade]} style={{ marginInlineEnd: 0 }}>
                {GRADE_LABEL[loc.grade]}
              </Tag>
            ) : (
              DASH
            )}
          </Descriptions.Item>
          <Descriptions.Item label="Station">{v(loc.station_label)}</Descriptions.Item>
          <Descriptions.Item label="Next station">
            {v(loc.next_station_label ?? (loc.section ? `Section ${loc.section}` : null))}
          </Descriptions.Item>
          <Descriptions.Item label="Chainage">
            {loc.chainage_km != null ? (
              fmtKm(loc.chainage_km)
            ) : (
              <span>
                <Typography.Text type="secondary" style={{ fontWeight: 400 }}>
                  Not available <InfoCircleOutlined />
                </Typography.Text>
                <Typography.Paragraph
                  type="secondary"
                  style={{ margin: "4px 0 0", fontWeight: 400, fontSize: 12 }}
                >
                  {CHAINAGE_NOTE}
                </Typography.Paragraph>
              </span>
            )}
          </Descriptions.Item>
          <Descriptions.Item label="From station">
            {v(fmtKm(loc.distance_from_station_km))}
          </Descriptions.Item>
          <Descriptions.Item label="Track">
            {v(trackLabel(loc.track_direction) ?? loc.track_raw)}
          </Descriptions.Item>
          <Descriptions.Item label="Speed">
            {v(loc.speed_kmh == null ? null : `${loc.speed_kmh} km/h`)}
          </Descriptions.Item>
          {loc.fault_id && (
            <Descriptions.Item label="OPMS fault ID">{loc.fault_id}</Descriptions.Item>
          )}
        </Descriptions>
      )}
      {loc?.source === "catalog" && (
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          Not found in the OPMS alarm export; shown from the alarm record.
        </Typography.Text>
      )}
    </Card>
  );
}
