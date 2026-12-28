import { useEffect, useState } from "react";

/** What the native app (pywebview) adds to the page; absent in a browser. */
declare global {
  interface Window {
    pywebview?: {
      api?: {
        pick_folder?: () => Promise<void>;
        use_drive?: () => Promise<void>;
        use_local?: () => Promise<void>;
        set_fullscreen?: (on: boolean) => Promise<void>;
        paint_title_bar?: (background: string, text: string) => Promise<void>;
      };
    };
  }
}

/** The native window's API, or undefined in a browser. It can arrive late. */
export function useDesktop() {
  const [, setArrived] = useState(0);
  useEffect(() => {
    const ready = () => setArrived((count) => count + 1);
    window.addEventListener("pywebviewready", ready);
    ready();
    return () => window.removeEventListener("pywebviewready", ready);
  }, []);
  return window.pywebview?.api;
}

/** Give the native window's title bar the colours of the app's top bar. */
export function paintTitleBar(): void {
  const style = getComputedStyle(document.documentElement);
  void window.pywebview?.api?.paint_title_bar?.(
    style.getPropertyValue("--surface-2").trim(),
    style.getPropertyValue("--text").trim(),
  );
}
