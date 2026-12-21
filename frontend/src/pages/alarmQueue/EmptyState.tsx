import { Empty } from "antd";

/** The Alarm Queue's empty table, in the same Ant Design style as the app's other empty states. */
export function EmptyState({ filtered }: { filtered: boolean }) {
  return (
    <Empty
      style={{ padding: "48px 0" }}
      description={filtered ? "No alarms match these filters" : "No alarms yet. New OPMS alarms will appear here."}
    />
  );
}
