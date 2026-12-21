/**
 * Sign-in for the Web MMI, using the OACS backend's session API.
 *
 * The browser only ever talks to this server. Two modes:
 *
 * - Backend mode (OACS_BACKEND_URL set): /api/v1/* is passed through to the FastAPI backend,
 *   which owns users and sessions (POST /auth/login, POST /auth/logout, GET /auth/me). Every
 *   other /api route here is checked by asking the backend whether the session cookie is live.
 * - Local mode (no OACS_BACKEND_URL): this server answers the same three auth routes itself,
 *   with one account from OACS_USER / OACS_PASSWORD, so the demo runs without the backend.
 *
 * Either way the browser sees one contract: an httpOnly `oacs_session` cookie scoped to /api,
 * and the backend's response and error shapes.
 */
import crypto from "node:crypto";
import http from "node:http";
import https from "node:https";
import express, { type Express, type Request, type Response, type NextFunction } from "express";
import {
  AUTH_PASSWORD,
  AUTH_USER,
  OACS_BACKEND_URL,
  OACS_MEDIA_TOKEN,
  SESSION_COOKIE_NAME,
  SESSION_IDLE_MINUTES,
  SESSION_MAX_MINUTES,
} from "./config.js";

export interface SignedInUser {
  id: string;
  username: string;
  display_name: string;
  email: string | null;
  must_change_password: boolean;
}

interface MeResponse {
  user: SignedInUser;
  session: { ends_at: string; expires_at: string; idle_timeout_seconds: number };
}

declare module "express-serve-static-core" {
  interface Request {
    user?: SignedInUser;
  }
}

function sendError(res: Response, status: number, code: string, message: string) {
  res.status(status).json({ error: { code, message } });
}

function readCookie(req: Request, name: string): string | undefined {
  const header = req.headers.cookie;
  if (!header) return undefined;
  for (const part of header.split(";")) {
    const eq = part.indexOf("=");
    if (eq < 0) continue;
    if (part.slice(0, eq).trim() === name) return decodeURIComponent(part.slice(eq + 1).trim());
  }
  return undefined;
}

/** Routes under /api that need no session. Paths are relative to /api. */
function isPublic(req: Request): boolean {
  return req.path === "/health";
}

/** Scripts (Label Studio, importers) fetch media with a shared token instead of a session. */
function hasMediaToken(req: Request): boolean {
  if (!OACS_MEDIA_TOKEN || req.path !== "/media") return false;
  const header = req.header("authorization") ?? "";
  const queryToken = typeof req.query.token === "string" ? req.query.token : "";
  const token = header.startsWith("Bearer ") ? header.slice(7) : queryToken;
  return token === OACS_MEDIA_TOKEN;
}

// ---------------------------------------------------------------------------------------------
// Backend mode
// ---------------------------------------------------------------------------------------------

const backend = OACS_BACKEND_URL ? new URL(OACS_BACKEND_URL) : null;

/** Pass a request through to the backend unchanged, streaming both ways. */
function proxyToBackend(req: Request, res: Response) {
  const target = backend!;
  if (req.method === "POST" && req.path === "/auth/logout") {
    // Do not let the session-check cache honour a session that is being ended.
    const token = readCookie(req, SESSION_COOKIE_NAME);
    if (token) checked.delete(token);
  }
  const transport = target.protocol === "https:" ? https : http;
  const forwardedFor = [req.headers["x-forwarded-for"], req.socket.remoteAddress]
    .flat()
    .filter(Boolean)
    .join(", ");
  const upstream = transport.request(
    {
      protocol: target.protocol,
      hostname: target.hostname,
      port: target.port,
      method: req.method,
      path: req.originalUrl,
      headers: {
        ...req.headers,
        host: target.host,
        "x-forwarded-for": forwardedFor,
        "x-forwarded-proto": req.protocol,
      },
    },
    (upstreamRes) => {
      res.writeHead(upstreamRes.statusCode ?? 502, upstreamRes.headers);
      upstreamRes.pipe(res);
    },
  );
  upstream.on("error", (err) => {
    console.error("[oacs] backend unreachable:", err.message);
    if (!res.headersSent) sendError(res, 502, "backend_unavailable", "The OACS backend is not reachable.");
    else res.destroy();
  });
  req.pipe(upstream);
}

// A short cache so a page that fires ten requests at once checks the session once. A session
// revoked elsewhere is still honoured here for at most this long.
const CHECK_CACHE_MS = 10_000;
const checked = new Map<string, { user: SignedInUser; until: number }>();

async function userFromBackend(token: string): Promise<SignedInUser | null> {
  const hit = checked.get(token);
  if (hit && hit.until > Date.now()) return hit.user;
  checked.delete(token);
  const res = await fetch(new URL("/api/v1/auth/me", backend!), {
    headers: { cookie: `${SESSION_COOKIE_NAME}=${encodeURIComponent(token)}` },
  });
  if (res.status === 401) return null;
  if (!res.ok) throw new Error(`auth check failed: ${res.status}`);
  const me = (await res.json()) as MeResponse;
  if (checked.size > 1000) checked.clear();
  checked.set(token, { user: me.user, until: Date.now() + CHECK_CACHE_MS });
  return me.user;
}

// ---------------------------------------------------------------------------------------------
// Local mode
// ---------------------------------------------------------------------------------------------

interface LocalSession {
  user: SignedInUser;
  createdAt: number;
  lastSeenAt: number;
  expiresAt: number;
}

const IDLE_MS = SESSION_IDLE_MINUTES * 60_000;
const MAX_MS = SESSION_MAX_MINUTES * 60_000;
const localSessions = new Map<string, LocalSession>();
const localUser: SignedInUser = {
  id: "00000000-0000-0000-0000-000000000000",
  username: AUTH_USER,
  display_name: AUTH_USER,
  email: null,
  must_change_password: false,
};

function hashToken(token: string) {
  return crypto.createHash("sha256").update(token).digest("hex");
}

function liveLocalSession(token: string | undefined): LocalSession | null {
  if (!token) return null;
  const key = hashToken(token);
  const s = localSessions.get(key);
  if (!s) return null;
  const now = Date.now();
  if (now >= s.expiresAt || now - s.lastSeenAt >= IDLE_MS) {
    localSessions.delete(key);
    return null;
  }
  s.lastSeenAt = now;
  return s;
}

function localMe(s: LocalSession): MeResponse {
  return {
    user: s.user,
    session: {
      ends_at: new Date(Math.min(s.expiresAt, s.lastSeenAt + IDLE_MS)).toISOString(),
      expires_at: new Date(s.expiresAt).toISOString(),
      idle_timeout_seconds: IDLE_MS / 1000,
    },
  };
}

function timingSafeEqual(a: string, b: string) {
  const ab = Buffer.from(a);
  const bb = Buffer.from(b);
  return ab.length === bb.length && crypto.timingSafeEqual(ab, bb);
}

function mountLocalAuth(app: Express) {
  const cookieOptions = {
    path: "/api",
    httpOnly: true,
    sameSite: "strict" as const,
    secure: process.env.NODE_ENV === "production",
  };
  const auth = express.Router();
  auth.use(express.json({ limit: "16kb" }));

  auth.post("/login", (req, res) => {
    const { username, password } = (req.body ?? {}) as { username?: unknown; password?: unknown };
    if (typeof username !== "string" || typeof password !== "string" || !username || !password) {
      return sendError(res, 422, "validation_error", "Enter a username and password.");
    }
    const ok = timingSafeEqual(username, AUTH_USER) && timingSafeEqual(password, AUTH_PASSWORD);
    if (!ok) return sendError(res, 401, "invalid_credentials", "Incorrect username or password");
    const token = crypto.randomBytes(32).toString("base64url");
    const now = Date.now();
    const session = { user: localUser, createdAt: now, lastSeenAt: now, expiresAt: now + MAX_MS };
    localSessions.set(hashToken(token), session);
    res.cookie(SESSION_COOKIE_NAME, token, { ...cookieOptions, maxAge: MAX_MS });
    res.setHeader("Cache-Control", "no-store");
    res.json(localMe(session));
  });

  auth.post("/logout", (req, res) => {
    const token = readCookie(req, SESSION_COOKIE_NAME);
    if (!liveLocalSession(token)) return sendError(res, 401, "not_authenticated", "Sign in to continue");
    localSessions.delete(hashToken(token!));
    res.clearCookie(SESSION_COOKIE_NAME, cookieOptions);
    res.status(204).end();
  });

  auth.get("/me", (req, res) => {
    const s = liveLocalSession(readCookie(req, SESSION_COOKIE_NAME));
    if (!s) return sendError(res, 401, "not_authenticated", "Sign in to continue");
    res.setHeader("Cache-Control", "no-store");
    res.json(localMe(s));
  });

  app.use("/api/v1/auth", auth);
  app.use("/api/v1", (_req, res) => sendError(res, 404, "not_found", "Not found"));
}

// ---------------------------------------------------------------------------------------------

/**
 * Mount the auth routes and the session check on every other /api route. Call before any body
 * parser, so proxied request bodies reach the backend untouched, and before the API routes.
 */
export function mountAuth(app: Express) {
  if (backend) {
    console.log(`[oacs] auth: OACS backend at ${backend.origin}`);
    app.use("/api/v1", proxyToBackend);
  } else {
    console.log(`[oacs] auth: local account "${AUTH_USER}" (set OACS_BACKEND_URL to use the backend)`);
    mountLocalAuth(app);
  }

  app.use("/api", async (req: Request, res: Response, next: NextFunction) => {
    if (isPublic(req) || hasMediaToken(req)) return next();
    const token = readCookie(req, SESSION_COOKIE_NAME);
    if (!token) return sendError(res, 401, "not_authenticated", "Sign in to continue");
    try {
      const user = backend ? await userFromBackend(token) : liveLocalSession(token)?.user ?? null;
      if (!user) return sendError(res, 401, "not_authenticated", "Sign in to continue");
      req.user = user;
      next();
    } catch (err) {
      console.error("[oacs] session check failed:", (err as Error).message);
      sendError(res, 502, "backend_unavailable", "The OACS backend is not reachable.");
    }
  });
}
