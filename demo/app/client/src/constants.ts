export const HUMAN_LABELS = ["True Arc", "No Arc", "Uncertain"];

export const MODEL_LABELS = ["Arc", "No Arc", "Not analyzed"];

export const CONTEXTS = ["Overlap", "Neutral Section", "Section Insulator"];

/** Demo / OPMS track-section vocabulary (see Demo Test Plan). */
export const SECTION_INFO: Record<
  string,
  { demoName: string; opmsFolder: string; description: string }
> = {
  "Section Insulator": {
    demoName: "Section Insulator (SI)",
    opmsFolder: "Section Insulator",
    description:
      "Clip from a section insulator (SI) — an overhead-line device that electrically separates adjacent sections.",
  },
  Overlap: {
    demoName: "Overlap",
    opmsFolder: "Overlap",
    description:
      "Clip from an overlap — the transition where the pantograph moves between adjacent feeding sections.",
  },
  "Neutral Section": {
    demoName: "Phase Break",
    opmsFolder: "Neutral Section",
    description:
      "Clip from a neutral section / phase break — an unpowered gap between electrified sections.",
  },
};

export function contextSectionTitle(label: string): string {
  return SECTION_INFO[label]?.demoName ?? label;
}

export function contextSectionDescription(label: string): string | null {
  return SECTION_INFO[label]?.description ?? null;
}

export function contextOpmsFolder(label: string): string {
  return SECTION_INFO[label]?.opmsFolder ?? label;
}

export function humanLabelColor(label: string | null): string {
  switch (label) {
    case "True Arc":
      return "red";
    case "No Arc":
    case "False Positive": // legacy label
      return "blue";
    case "Uncertain":
      return "gold";
    default:
      return "default";
  }
}

export function modelLabelColor(label: string): string {
  if (label === "Arc") return "red";
  if (label === "No Arc") return "green";
  return "default"; // Not analyzed
}

/** Map a model prediction to a simple Yes/No/— display. */
export function modelArcText(arc: boolean | null): string {
  if (arc === true) return "Yes";
  if (arc === false) return "No";
  return "—";
}

export function contextColor(ctx: string): string {
  switch (ctx) {
    case "Overlap":
      return "purple";
    case "Neutral Section":
      return "cyan";
    case "Section Insulator":
      return "magenta";
    default:
      return "default";
  }
}

export function fmtMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—";
  return `${(ms / 1000).toFixed(2)}s`;
}
