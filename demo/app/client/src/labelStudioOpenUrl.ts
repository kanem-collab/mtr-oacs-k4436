/** Browser base URL for Label Studio (demo LAN host). Server import may still use localhost. */
export const LABEL_STUDIO_OPEN_BASE = "http://192.168.50.214:8081";

export function labelStudioProjectDataUrl(projectId: number | null | undefined): string | null {
  if (projectId == null) return null;
  return `${LABEL_STUDIO_OPEN_BASE}/projects/${projectId}/data`;
}

export function labelStudioTaskUrl(
  projectId: number | null | undefined,
  taskId: number | null | undefined,
): string | null {
  const base = labelStudioProjectDataUrl(projectId);
  if (!base || taskId == null) return null;
  return `${base}?task=${taskId}`;
}