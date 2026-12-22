/**
 * How the classification table records each class: its recording field, and how a reviewer tells
 * the class apart. Codes are the class list's. A class the table does not name is shown under
 * "Other classes", so none is hidden.
 */
export interface ReviewField {
  title: string;
  /** Shown under the title, in the table's words. */
  hint?: string;
  codes: string[];
  /** The arcs marked on the timeline belong here. */
  arcs?: boolean;
}

export const REVIEW_FIELDS: ReviewField[] = [
  { title: "Spark severity", codes: ["normal_spark", "spark", "excessive_spark", "yellow_flame"] },
  { title: "Equipment", codes: ["section_insulator", "overlap", "phase_break_neutral_section"] },
  { title: "Arc duration", codes: ["arc_short_duration", "arc_long_duration"], arcs: true },
  { title: "Other arc", hint: "After ruling out the classes above.", codes: ["arc_other"] },
];

/** The table's "How it is recorded" column. */
export const CLASS_DESCRIPTIONS: Record<string, string> = {
  normal_spark: "Small, low-intensity discharge at the contact point",
  spark: "Clear, localised discharge of intermediate intensity",
  excessive_spark: "Bright discharge obscures contact-point detail",
  yellow_flame: "Sustained yellow or orange flame-like discharge",
  section_insulator: "Identify by video, landmark or equipment mapping",
  overlap: "Subtypes: OCS Overlap and ORCR Overlap",
  phase_break_neutral_section: "Identify by video, landmark or equipment mapping",
  arc_short_duration: "Verified duration below the agreed threshold",
  arc_long_duration: "Verified duration at or above the agreed threshold",
  arc_other: "Confirmed arc after ruling out Classes 1–9",
};
