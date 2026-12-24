import { useSyncExternalStore } from "react";

/** Phones and tablets: the main pointer is a finger. A desktop with a mouse never matches, however narrow. */
const TOUCH = "(pointer: coarse)";

export const isTouch = () => window.matchMedia?.(TOUCH).matches ?? false;

const subscribe = (onChange: () => void) => {
  const media = window.matchMedia?.(TOUCH);
  media?.addEventListener("change", onChange);
  return () => media?.removeEventListener("change", onChange);
};

export const useTouch = () => useSyncExternalStore(subscribe, isTouch, () => false);
