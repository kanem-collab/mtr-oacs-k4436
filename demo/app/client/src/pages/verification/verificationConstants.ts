import type { ApiSide } from "./mapEventToDetections";
import type { UiSide as Side } from "./mapEventToDetections";

export const VERIFICATION_LABEL_COL = 168;
export const VERIFICATION_COL_GAP = 8;

export type LaneFilter = "both" | Side;

export const API_SIDES: ApiSide[] = ["left", "right"];
export const ZERO_SIDE_TIMES: Record<Side, number> = { L: 0, R: 0 };
export const ZERO_SIDE_PLAYING: Record<Side, boolean> = { L: false, R: false };