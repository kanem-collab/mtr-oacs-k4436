import { store } from "../server/store.js";

store.load();
const result = await store.clearAlarmQueue();
console.log(result);