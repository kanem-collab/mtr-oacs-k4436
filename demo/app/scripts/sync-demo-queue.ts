import { store } from "../server/store.js";

store.load();
store.loadSparkDetections();
store.loadEquipmentDetections();
const result = await store.configureDemoV21AlarmQueue();
console.log(result);
const views = store.allViews().filter((v) => v.metadata?.in_alarm_queue === true);
for (const v of views) {
  console.log(
    v.event_id,
    v.metadata.demo_sample,
    "spark:",
    v.spark_detection.status,
    "ohl:",
    v.equipment_detection.status,
  );
}