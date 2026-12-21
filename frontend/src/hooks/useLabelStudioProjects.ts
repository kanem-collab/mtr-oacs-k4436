import { useEffect, useState } from "react";
import {
  fetchLabelStudioProjects,
  type LabelStudioProjectsResponse,
} from "../api";

const STORAGE_KEY = "oacs_label_studio_project_id";

export function useLabelStudioProjects() {
  const [catalog, setCatalog] = useState<LabelStudioProjectsResponse | null>(null);
  const [projectId, setProjectIdState] = useState<number | null>(null);

  useEffect(() => {
    fetchLabelStudioProjects()
      .then((data) => {
        setCatalog(data);
        const stored = localStorage.getItem(STORAGE_KEY);
        const storedId = stored ? Number(stored) : NaN;
        if (Number.isFinite(storedId) && data.projects.some((p) => p.id === storedId)) {
          setProjectIdState(storedId);
          return;
        }
        setProjectIdState(data.default_project_id);
      })
      .catch(() => setCatalog(null));
  }, []);

  const setProjectId = (id: number | null) => {
    setProjectIdState(id);
    if (id !== null) localStorage.setItem(STORAGE_KEY, String(id));
    else localStorage.removeItem(STORAGE_KEY);
  };

  const selectedProject = catalog?.projects.find((p) => p.id === projectId) ?? null;
  const openUrl =
    catalog?.label_studio_url && projectId
      ? `${catalog.label_studio_url}/projects/${projectId}/data`
      : null;

  return {
    catalog,
    projectId,
    setProjectId,
    selectedProject,
    openUrl,
    configured: catalog?.configured ?? false,
  };
}