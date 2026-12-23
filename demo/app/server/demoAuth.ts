import { randomBytes } from "node:crypto";
import type { Express, Request, Response } from "express";
import { AUTH_PASSWORD, AUTH_USER, DEMO_AUTH_ENABLED } from "./config.js";

const COOKIE = "oacs_session";
const COOKIE_PATH = "/api";
const IDLE_MS = 8 * 60 * 60 * 1000;
const MAX_MS = 24 * 60 * 60 * 1000;

type Session = {
  username: string;
  displayName: string;
  createdAt: number;
  lastActivityAt: number;
  expiresAt: number;
};

const sessions = new Map<string, Session>();

function parseCookies(header: string | undefined): Record<string, string> {
  const out: Record<string, string> = {};
  if (!header) return out;
  for (const part of header.split(";")) {
    const i = part.indexOf("=");
    if (i < 1) continue;
    out[part.slice(0, i).trim()] = decodeURIComponent(part.slice(i + 1).trim());
  }
  return out;
}

function endsAt(session: Session): number {
  return Math.min(session.lastActivityAt + IDLE_MS, session.expiresAt);
}

function mePayload(session: Session) {
  const now = Date.now();
  return {
    user: {
      id: "00000000-0000-4000-8000-000000000001",
      username: session.username,
      display_name: session.displayName,
      email: null,
      must_change_password: false,
    },
    session: {
      ends_at: new Date(endsAt(session)).toISOString(),
      expires_at: new Date(session.expiresAt).toISOString(),
      idle_timeout_seconds: Math.floor(IDLE_MS / 1000),
    },
  };
}

function getSession(req: Request): Session | null {
  const token = parseCookies(req.headers.cookie)[COOKIE];
  if (!token) return null;
  const session = sessions.get(token);
  if (!session) return null;
  const now = Date.now();
  if (now >= session.expiresAt || now >= endsAt(session)) {
    sessions.delete(token);
    return null;
  }
  session.lastActivityAt = now;
  return session;
}

function setCookie(res: Response, token: string) {
  const maxAge = Math.floor(MAX_MS / 1000);
  res.setHeader(
    "Set-Cookie",
    `${COOKIE}=${encodeURIComponent(token)}; Path=${COOKIE_PATH}; HttpOnly; SameSite=Strict; Max-Age=${maxAge}`,
  );
  res.setHeader("Cache-Control", "no-store");
}

function clearCookie(res: Response) {
  res.setHeader(
    "Set-Cookie",
    `${COOKIE}=; Path=${COOKIE_PATH}; HttpOnly; SameSite=Strict; Max-Age=0`,
  );
}

function appError(res: Response, status: number, code: string, message: string) {
  res.status(status).json({ error: { code, message } });
}

/** FastAPI-compatible session auth for single-port deploy-local (oacs / oacs by default). */
export function registerDemoAuth(app: Express): void {
  if (!DEMO_AUTH_ENABLED) return;

  app.post("/api/v1/auth/login", (req, res) => {
    const username = String(req.body?.username ?? "");
    const password = String(req.body?.password ?? "");
    if (!username || !password) {
      return appError(res, 422, "validation_error", "Enter a username and password.");
    }
    if (username !== AUTH_USER || password !== AUTH_PASSWORD) {
      return appError(res, 401, "invalid_credentials", "Incorrect username or password");
    }
    const token = randomBytes(24).toString("hex");
    const now = Date.now();
    sessions.set(token, {
      username,
      displayName: username,
      createdAt: now,
      lastActivityAt: now,
      expiresAt: now + MAX_MS,
    });
    setCookie(res, token);
    res.json(mePayload(sessions.get(token)!));
  });

  app.get("/api/v1/auth/me", (req, res) => {
    const session = getSession(req);
    if (!session) {
      return appError(res, 401, "not_authenticated", "Not authenticated");
    }
    res.json(mePayload(session));
  });

  app.post("/api/v1/auth/logout", (req, res) => {
    const token = parseCookies(req.headers.cookie)[COOKIE];
    if (token) sessions.delete(token);
    clearCookie(res);
    res.status(204).end();
  });

  console.log(
    `[oacs] demo auth on /api/v1/auth (user ${JSON.stringify(AUTH_USER)}; set OACS_DEMO_AUTH=0 when using FastAPI backend)`,
  );
}