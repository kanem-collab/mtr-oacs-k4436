/**
 * Users, roles and connected systems (the backend's /users, /roles and /systems).
 * The server refuses anything beyond the caller's own permissions; the pages use `within` to
 * not offer it in the first place.
 */
import { ApiError, BACKEND, jsonFetch, sendOnly } from "./api";

export interface Permission {
  code: string;
  description: string;
}

export interface Role {
  code: string;
  name: string;
  description: string;
  permissions: string[];
  user_count: number;
  /** Cannot be deleted. */
  is_default: boolean;
  /** Cannot be changed either. */
  is_protected: boolean;
}

export interface UserAccount {
  id: string;
  username: string;
  display_name: string;
  email: string | null;
  is_active: boolean;
  must_change_password: boolean;
  locked_until: string | null;
  last_login_at: string | null;
  created_at: string;
  roles: { code: string; name: string }[];
  lines: string[];
}

export interface SystemKey {
  id: string;
  prefix: string;
  created_at: string;
  expires_at: string;
  revoked_at: string | null;
  last_used_at: string | null;
}

export interface ConnectedSystem {
  id: string;
  name: string;
  description: string;
  is_active: boolean;
  created_at: string;
  permissions: string[];
  keys: SystemKey[];
}

const send = <T>(method: string, path: string, body: unknown) =>
  jsonFetch<T>(`${BACKEND}${path}`, { method, body: JSON.stringify(body) });

/** Whether all of `permissions` are among the caller's `own`. */
export const within = (permissions: string[], own: string[]) =>
  permissions.every((p) => own.includes(p));

/** What to tell the user about a failed call: the backend's own words when it sent any. */
export const errorText = (err: unknown) =>
  err instanceof ApiError && err.code
    ? err.message
    : "Could not reach the server. Try again in a moment.";

// ---- Users ----------------------------------------------------------------

export interface UserQuery {
  search?: string;
  role?: string;
  active?: boolean;
  limit: number;
  offset: number;
}

export function fetchUsers(q: UserQuery) {
  const params = new URLSearchParams({ limit: String(q.limit), offset: String(q.offset) });
  if (q.search) params.set("search", q.search);
  if (q.role) params.set("role", q.role);
  if (q.active !== undefined) params.set("active", String(q.active));
  return jsonFetch<{ items: UserAccount[]; total: number }>(`${BACKEND}users?${params}`);
}

export const createUser = (user: {
  username: string;
  display_name: string;
  email: string | null;
  password: string;
  roles: string[];
  lines: string[];
}) => send<UserAccount>("POST", "users", user);

export const updateUser = (
  id: string,
  change: { display_name?: string; email?: string; is_active?: boolean },
) => send<UserAccount>("PATCH", `users/${id}`, change);

export const setUserRoles = (id: string, roles: string[]) =>
  send<UserAccount>("PUT", `users/${id}/roles`, { roles });

export const setUserLines = (id: string, lines: string[]) =>
  send<UserAccount>("PUT", `users/${id}/lines`, { lines });

export const resetUserPassword = (id: string, password: string) =>
  sendOnly(`${BACKEND}users/${id}/password`, { method: "PUT", body: JSON.stringify({ password }) });

export const deleteUser = (id: string) => sendOnly(`${BACKEND}users/${id}`, { method: "DELETE" });

// ---- Roles ----------------------------------------------------------------

export const fetchPermissions = () => jsonFetch<Permission[]>(`${BACKEND}permissions`);
export const fetchRoles = () => jsonFetch<Role[]>(`${BACKEND}roles`);

type RoleFields = Pick<Role, "name" | "description" | "permissions">;

export const createRole = (role: RoleFields & { code: string }) => send<Role>("POST", "roles", role);
export const updateRole = (code: string, role: Partial<RoleFields>) =>
  send<Role>("PATCH", `roles/${code}`, role);
export const deleteRole = (code: string) => sendOnly(`${BACKEND}roles/${code}`, { method: "DELETE" });

// ---- Connected systems ----------------------------------------------------

export const fetchSystems = () => jsonFetch<ConnectedSystem[]>(`${BACKEND}systems`);

type SystemFields = Pick<ConnectedSystem, "name" | "description" | "permissions">;

export const createSystem = (system: SystemFields) => send<ConnectedSystem>("POST", "systems", system);
export const updateSystem = (id: string, change: Partial<SystemFields & { is_active: boolean }>) =>
  send<ConnectedSystem>("PATCH", `systems/${id}`, change);

/** The key itself is in this answer only; the server cannot show it again. */
export const createSystemKey = (id: string, days: number) =>
  send<SystemKey & { key: string }>("POST", `systems/${id}/keys`, { days });
export const revokeSystemKey = (id: string, keyId: string) =>
  sendOnly(`${BACKEND}systems/${id}/keys/${keyId}`, { method: "DELETE" });
