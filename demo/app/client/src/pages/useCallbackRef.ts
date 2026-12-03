import { useCallback, useLayoutEffect, useRef } from "react";

/**
 * Returns a stable function identity that always calls the latest callback.
 * Useful for handlers referenced inside animation-frame loops where we don't
 * want to re-subscribe on every render.
 */
export function useCallbackRef<A extends unknown[], R>(
  fn: (...args: A) => R,
): (...args: A) => R {
  const ref = useRef(fn);
  useLayoutEffect(() => {
    ref.current = fn;
  });
  return useCallback((...args: A) => ref.current(...args), []);
}
