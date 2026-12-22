import { createContext, useContext } from "react";

/** Permission codes of the signed-in user, from /auth/me. The server checks them again. */
export const PermissionsContext = createContext<readonly string[]>([]);

/** Whether the signed-in user may do this. Only decides what to show. */
export const useCan = (permission: string) => useContext(PermissionsContext).includes(permission);
