import { createContext, useContext } from "react";
import type { Me } from "./api";

/** The signed-in user. The shell provides it to every page. */
export const MeContext = createContext<Me | null>(null);

/** Whether the signed-in user may do this. Only decides what to show; the server checks again. */
export const useCan = (permission: string) =>
  useContext(MeContext)?.permissions.includes(permission) ?? false;

/** Codes of the lines the user covers. Empty when not assigned: start with every line. */
export const useMyLines = () => useContext(MeContext)?.lines ?? [];
