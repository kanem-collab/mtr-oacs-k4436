import {
  LABEL_STUDIO_EMAIL,
  LABEL_STUDIO_PASSWORD,
  LABEL_STUDIO_PROJECT_ID,
  LABEL_STUDIO_URL,
} from "./config.js";

export function labelStudioConfigured(): boolean {
  return Boolean(
    LABEL_STUDIO_URL && LABEL_STUDIO_EMAIL && LABEL_STUDIO_PASSWORD && LABEL_STUDIO_PROJECT_ID,
  );
}

type Jar = Map<string, string>;

let session: Jar | null = null;

function cookieHeader(jar: Jar): string {
  return [...jar.entries()].map(([key, value]) => `${key}=${value}`).join("; ");
}

function storeCookies(jar: Jar, res: Response) {
  const lines =
    typeof res.headers.getSetCookie === "function" ? res.headers.getSetCookie() : [];
  for (const line of lines) {
    const pair = line.split(";")[0] ?? "";
    const eq = pair.indexOf("=");
    if (eq > 0) jar.set(pair.slice(0, eq).trim(), pair.slice(eq + 1).trim());
  }
}

async function login(): Promise<Jar> {
  const base = LABEL_STUDIO_URL.replace(/\/$/, "");
  const jar: Jar = new Map();
  const page = await fetch(`${base}/user/login`);
  storeCookies(jar, page);
  const html = await page.text();
  const csrf = /name="csrfmiddlewaretoken" value="([^"]+)"/.exec(html)?.[1];
  if (!csrf) throw new Error("Label Studio login page had no CSRF token");
  const body = new URLSearchParams({
    email: LABEL_STUDIO_EMAIL,
    password: LABEL_STUDIO_PASSWORD,
    csrfmiddlewaretoken: csrf,
  });
  const res = await fetch(`${base}/user/login`, {
    method: "POST",
    redirect: "manual",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
      Referer: `${base}/user/login`,
      Cookie: cookieHeader(jar),
    },
    body,
  });
  storeCookies(jar, res);
  if (res.status >= 400) throw new Error(`Label Studio login failed (${res.status})`);
  if (!jar.has("sessionid")) throw new Error("Label Studio login did not return a session");
  return jar;
}

async function studioFetch(path: string, init: RequestInit, retry = true): Promise<Response> {
  if (!session) session = await login();
  const headers = new Headers(init.headers);
  headers.set("Cookie", cookieHeader(session));
  headers.set("Referer", LABEL_STUDIO_URL);
  const csrf = session.get("csrftoken");
  if (csrf && init.method && init.method !== "GET") headers.set("X-CSRFToken", csrf);
  const res = await fetch(`${LABEL_STUDIO_URL.replace(/\/$/, "")}${path}`, { ...init, headers });
  if ((res.status === 401 || res.status === 403) && retry) {
    session = null;
    return studioFetch(path, init, false);
  }
  return res;
}

export interface ImportedTask {
  taskId: number | null;
  error: string | null;
}

/** Add one labeling task to the Positive classes project. */
export async function importLabelTask(
  data: Record<string, string | number>,
): Promise<ImportedTask> {
  const res = await studioFetch(
    `/api/projects/${LABEL_STUDIO_PROJECT_ID}/import?commit_to_project=true&return_task_ids=true`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify([data]),
    },
  );
  const text = await res.text();
  if (!res.ok) return { taskId: null, error: text.slice(0, 500) };
  try {
    const body = JSON.parse(text) as { task_ids?: number[]; task_count?: number };
    return { taskId: body.task_ids?.[0] ?? null, error: null };
  } catch {
    return { taskId: null, error: null };
  }
}
