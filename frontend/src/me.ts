import { createContext, useContext } from "react";
import type { Me } from "./api";

/** The signed-in user. The shell provides it to every page. */
export const MeContext = createContext<Me | null>(null);

/** Whether the signed-in user may do this. Only decides what to show; the server checks again. */
export const useCan = (permission: string) =>
  useContext(MeContext)?.permissions.includes(permission) ?? false;

/** Codes of the lines the user covers. Empty when not assigned: start with every line. */
export const useMyLines = () => useContext(MeContext)?.lines ?? [];

/** Reads the signed-in user again, after a change to their own account or role. */
export const RefreshMeContext = createContext<() => void>(() => {});
export const useRefreshMe = () => useContext(RefreshMeContext);

/** The signed-in user; only for pages inside the shell. */
export function useMe(): Me {
  const me = useContext(MeContext);
  if (!me) throw new Error("useMe outside the signed-in shell");
  return me;
}
