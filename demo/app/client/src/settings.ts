export const DEFAULT_EQUIPMENT_CONF_THRESHOLD = 0.35;

const EQUIPMENT_CONF_THRESHOLD_KEY = "oacs.equipmentConfThreshold";

export function clampEquipmentConfThreshold(value: number): number {
  return Math.max(0.01, Math.min(0.99, value));
}

export function getSavedEquipmentConfThreshold(): number {
  if (typeof window === "undefined") return DEFAULT_EQUIPMENT_CONF_THRESHOLD;
  const raw = window.localStorage.getItem(EQUIPMENT_CONF_THRESHOLD_KEY);
  if (!raw) return DEFAULT_EQUIPMENT_CONF_THRESHOLD;
  const value = Number(raw);
  return Number.isFinite(value)
    ? clampEquipmentConfThreshold(value)
    : DEFAULT_EQUIPMENT_CONF_THRESHOLD;
}

export function saveEquipmentConfThreshold(value: number): number {
  const clamped = clampEquipmentConfThreshold(value);
  window.localStorage.setItem(EQUIPMENT_CONF_THRESHOLD_KEY, String(clamped));
  return clamped;
}
