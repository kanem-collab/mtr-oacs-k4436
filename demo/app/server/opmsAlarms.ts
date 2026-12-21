import fs from "node:fs";
import { OPMS_ALARMS_CSV } from "./config.js";
import type { AlarmLocation, CatalogRecord, OpmsAlarm, TrackDirection } from "./types.js";

/**
 * East Rail Line stations as the OPMS export names them (simplified Chinese),
 * south to north. `order` lets the report list stations along the line.
 */
const ERL_STATIONS: Record<string, { en: string; code: string; order: number }> = {
  金钟: { en: "Admiralty", code: "ADM", order: 1 },
  会展: { en: "Exhibition Centre", code: "EXC", order: 2 },
  红磡: { en: "Hung Hom", code: "HUH", order: 3 },
  旺角东: { en: "Mong Kok East", code: "MKK", order: 4 },
  九龙塘: { en: "Kowloon Tong", code: "KOT", order: 5 },
  大围: { en: "Tai Wai", code: "TAW", order: 6 },
  沙田: { en: "Sha Tin", code: "SHT", order: 7 },
  火炭: { en: "Fo Tan", code: "FOT", order: 8 },
  马场: { en: "Racecourse", code: "RAC", order: 9 },
  大学: { en: "University", code: "UNI", order: 10 },
  大埔墟: { en: "Tai Po Market", code: "TAP", order: 11 },
  太和: { en: "Tai Wo", code: "TWO", order: 12 },
  粉岭: { en: "Fanling", code: "FAN", order: 13 },
  上水: { en: "Sheung Shui", code: "SHS", order: 14 },
  罗湖: { en: "Lo Wu", code: "LOW", order: 15 },
  落马洲: { en: "Lok Ma Chau", code: "LMC", order: 16 },
};

const UNKNOWN_STATION = "未知站点";

/** OPMS line codes, from the NANNAR openAPI spec v1.5 ("Explanation of line numbers"). */
const LINE_NAMES: Record<string, string> = {
  erl: "East Rail Line",
  tml: "Tuen Ma Line",
  tml2: "Tuen Ma Line",
  tcl: "Tung Chung Line",
  tcl2: "Tung Chung Line",
  ktl: "Kwun Tong Line",
  sil: "South Island Line",
  ael: "Airport Express",
  lrl: "Light Rail",
};

export function lineName(code: string | null | undefined): string | null {
  if (!code) return null;
  return LINE_NAMES[code.toLowerCase()] ?? code.toUpperCase();
}

/** OPMS fault types (faultType) in English; unknown ones are shown as OPMS sends them. */
const FAULT_TYPES: Record<string, string> = {
  燃弧时长: "Arc duration",
};

function faultTypeName(raw: string | null): string | null {
  if (!raw) return null;
  return FAULT_TYPES[raw] ?? raw;
}

export function stationOrder(station: string): number {
  return ERL_STATIONS[station]?.order ?? 999;
}

export function stationLabel(station: string | null): string {
  if (!station || station === UNKNOWN_STATION) return "Unknown station";
  const s = ERL_STATIONS[station];
  return s ? `${s.en} (${s.code})` : station;
}

function trackDirection(raw: string | null | undefined): TrackDirection | null {
  if (!raw) return null;
  if (raw.includes("上行")) return "up";
  if (raw.includes("下行")) return "down";
  return null;
}

function num(raw: string | undefined): number | null {
  if (raw === undefined || raw.trim() === "") return null;
  const n = Number(raw);
  return Number.isFinite(n) ? n : null;
}

/**
 * "大学-大埔墟" -> station 大学, next station 大埔墟.
 * "大埔墟-HTD_E1-E6" -> station 大埔墟, section HTD_E1-E6 (no next station).
 */
export function parseFaultSection(raw: string | null | undefined): {
  station: string | null;
  next_station: string | null;
  section: string | null;
} {
  const s = (raw ?? "").trim();
  if (!s) return { station: null, next_station: null, section: null };
  const dash = s.indexOf("-");
  if (dash < 0) return { station: s, next_station: null, section: null };
  const first = s.slice(0, dash);
  const rest = s.slice(dash + 1);
  if (ERL_STATIONS[rest]) return { station: first, next_station: rest, section: null };
  return { station: first, next_station: null, section: rest };
}

function grade(raw: string): OpmsAlarm["grade"] {
  if (raw.includes("二级")) return "serious";
  if (raw.includes("三级")) return "general";
  if (raw.includes("一级")) return "critical";
  if (raw.includes("正常")) return "normal";
  return null;
}

/** RFC 4180 CSV: quoted fields may hold commas, quotes ("") and line breaks. */
function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else quoted = false;
      } else field += c;
    } else if (c === '"') quoted = true;
    else if (c === ",") {
      row.push(field);
      field = "";
    } else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else field += c;
  }
  if (field !== "" || row.length) {
    row.push(field);
    rows.push(row);
  }
  return rows;
}

function toAlarm(r: Record<string, string>): OpmsAlarm | null {
  const datetime = (r.DateTime ?? "").trim();
  if (!r.FaultID || !datetime) return null;
  const { station, next_station, section } = parseFaultSection(r.FaultSection);
  return {
    fault_id: r.FaultID.trim(),
    datetime,
    date: datetime.slice(0, 10),
    month: datetime.slice(0, 7),
    line: (r.LineName ?? "").trim() || null,
    car_id: (r.CarID ?? "").trim() || null,
    fault_item: (r.FaultItem ?? "").trim() || null,
    fault_type: (r.FaultType ?? "").trim() || null,
    unit: (r.Unit ?? "").trim() || null,
    arc_ms: num(r.FaultValue),
    grade: grade(r.FaultGrande ?? ""),
    grade_raw: (r.FaultGrande ?? "").trim() || null,
    track_raw: (r.Track ?? "").trim() || null,
    track_direction: trackDirection(r.Track),
    station: station === UNKNOWN_STATION ? null : station,
    next_station,
    section,
    chainage_km: num(r.Chainage),
    distance_from_station_km: num(r.DistanceFromLastStationKM),
    speed_kmh: num(r.Speed),
  };
}

let cache: { mtimeMs: number; alarms: OpmsAlarm[]; byDatetime: Map<string, OpmsAlarm> } | null =
  null;

function load() {
  let mtimeMs: number;
  try {
    mtimeMs = fs.statSync(OPMS_ALARMS_CSV).mtimeMs;
  } catch {
    cache = { mtimeMs: -1, alarms: [], byDatetime: new Map() };
    return cache;
  }
  if (cache && cache.mtimeMs === mtimeMs) return cache;

  const text = fs.readFileSync(OPMS_ALARMS_CSV, "utf8").replace(/^\uFEFF/, "");
  const [header, ...lines] = parseCsv(text);
  const alarms: OpmsAlarm[] = [];
  const seen = new Set<string>();
  for (const cells of lines) {
    if (cells.length < 2) continue;
    const r: Record<string, string> = {};
    header.forEach((h, i) => (r[h.trim()] = cells[i] ?? ""));
    const a = toAlarm(r);
    // The export can repeat a fault once per inference row; keep the first.
    if (!a || seen.has(a.fault_id)) continue;
    seen.add(a.fault_id);
    alarms.push(a);
  }
  alarms.sort((a, b) => (a.datetime < b.datetime ? -1 : 1));
  const byDatetime = new Map(alarms.map((a) => [a.datetime, a]));
  cache = { mtimeMs, alarms, byDatetime };
  console.log(`[oacs] OPMS alarms: ${alarms.length} from ${OPMS_ALARMS_CSV}`);
  return cache;
}

export function opmsAlarms(): OpmsAlarm[] {
  return load().alarms;
}

function locationFrom(a: Partial<OpmsAlarm>, source: AlarmLocation["source"]): AlarmLocation {
  const station = a.station ?? null;
  const next = a.next_station ?? null;
  return {
    source,
    fault_id: a.fault_id ?? null,
    line: a.line ?? null,
    line_name: lineName(a.line),
    train: a.car_id ?? null,
    fault_item: a.fault_item ?? null,
    fault_type: a.fault_type ?? null,
    fault_type_name: faultTypeName(a.fault_type ?? null),
    fault_value: a.arc_ms ?? null,
    unit: a.unit ?? null,
    station,
    station_label: station ? stationLabel(station) : null,
    next_station: next,
    next_station_label: next ? stationLabel(next) : null,
    section: a.section ?? null,
    chainage_km: a.chainage_km ?? null,
    distance_from_station_km: a.distance_from_station_km ?? null,
    track_direction: a.track_direction ?? null,
    track_raw: a.track_raw ?? null,
    speed_kmh: a.speed_kmh ?? null,
    grade: a.grade ?? null,
    arc_ms: a.arc_ms ?? null,
  };
}

/**
 * Where an alarm happened. Matched to the OPMS export by its timestamp
 * (catalog sort_key == OPMS DateTime); otherwise read from the catalog's own
 * metadata (fault_section, track, speed_kmh), which carries fewer fields.
 */
export function locationForEvent(rec: CatalogRecord): AlarmLocation | null {
  const hit = load().byDatetime.get(rec.sort_key);
  if (hit) return locationFrom(hit, "opms");

  const m = rec.metadata ?? {};
  const sectionRaw = typeof m.fault_section === "string" ? m.fault_section : null;
  const trackRaw = typeof m.track === "string" ? m.track : null;
  const speed = typeof m.speed_kmh === "number" ? m.speed_kmh : null;
  const chainage = typeof m.chainage_km === "number" ? m.chainage_km : null;
  const arcMs = typeof m.overlay_arc_duration_ms === "number" ? m.overlay_arc_duration_ms : null;
  if (!sectionRaw && !trackRaw && speed === null && chainage === null && arcMs === null) return null;
  const parsed = parseFaultSection(sectionRaw);
  return locationFrom(
    {
      ...parsed,
      line: rec.line ?? null,
      station: parsed.station === UNKNOWN_STATION ? null : parsed.station,
      track_raw: trackRaw,
      track_direction: trackDirection(trackRaw),
      speed_kmh: speed,
      chainage_km: chainage,
      arc_ms: arcMs,
      unit: arcMs != null ? "ms" : null,
    },
    "catalog",
  );
}
