/** Sidebar, split, narrow-screen pane and dialog state. */
import { useCallback, useEffect, useRef, useState } from "react";
import type { PreferencesState } from "./preferences";
import { isTouch, useTouch } from "../lib/touch";

const SIDEBAR_KEY = "chordc.sidebar";
const SPLIT_KEY = "chordc.split";
const PANE_KEY = "chordc.pane";
const SEEN_KEY = "chordc.seenWelcome";
const NARROW = "(max-width: 900px)";

type Pane = "editor" | "preview";

const isNarrow = () => window.matchMedia?.(NARROW).matches ?? false;
const storedPane = (): Pane =>
  localStorage.getItem(PANE_KEY) === "preview" ? "preview" : "editor";
const clampSplit = (value: number) => Math.min(80, Math.max(20, Math.round(value)));

const typing = () =>
  document.activeElement?.matches(
    'textarea, [contenteditable="true"], input:not([type="checkbox"], [type="radio"], [type="range"], [type="button"], [type="file"])',
  ) ?? false;

/** By finger: --vvh is the height left above the keyboard, kb-open says it is up. */
function useKeyboardViewport() {
  const touch = useTouch();
  useEffect(() => {
    const view = window.visualViewport;
    if (!touch || !view) return;
    const root = document.documentElement;
    /** Tallest height seen per width: the height without a keyboard. */
    const full = new Map<number, number>();
    const update = () => {
      // Pinch zoom shrinks the visual viewport too; that is not a keyboard.
      if (view.scale > 1.01) return;
      const width = window.innerWidth;
      const focused = typing();
      const height = view.height;
      const base = focused ? Math.max(full.get(width) ?? 0, window.innerHeight) : height;
      full.set(width, base);
      const keyboard = focused && base - height > 150;
      root.style.setProperty("--vvh", `${Math.round(height)}px`);
      root.classList.toggle("kb-open", keyboard);
      root.classList.toggle("kb-short", keyboard && height < 260);
      // iOS scrolls the page to the caret; the app already fits above the keyboard.
      if (keyboard && window.scrollY && document.activeElement?.closest(".cm-editor")) window.scrollTo(0, 0);
    };
    const later = () => window.setTimeout(update, 0);
    update();
    view.addEventListener("resize", update);
    view.addEventListener("scroll", update);
    document.addEventListener("focusin", update);
    document.addEventListener("focusout", later);
    return () => {
      view.removeEventListener("resize", update);
      view.removeEventListener("scroll", update);
      document.removeEventListener("focusin", update);
      document.removeEventListener("focusout", later);
      root.style.removeProperty("--vvh");
      root.classList.remove("kb-open", "kb-short");
    };
  }, [touch]);
}

export function useLayout(
  ready: boolean,
  { preferences, preferencesLoadedRef, updatePreferences }: PreferencesState,
) {
  // On narrow screens the sidebar is an overlay, so start it closed.
  const [sidebarOpen, setSidebarOpen] = useState(
    () => !isNarrow() && localStorage.getItem(SIDEBAR_KEY) !== "0",
  );
  const [splitPct, setSplitPctState] = useState(() => {
    const value = Number(localStorage.getItem(SPLIT_KEY));
    return Number.isFinite(value) && value >= 20 && value <= 80 ? value : 50;
  });
  const [singlePane, setSinglePane] = useState<Pane | null>(null);
  const [narrow, setNarrow] = useState(isNarrow);
  const [optionsOpen, setOptionsOpen] = useState(false);
  const [newChartOpen, setNewChartOpen] = useState<boolean | { folder: string }>(false);
  const [demosOpen, setDemosOpen] = useState(false);
  const [seenWelcome, setSeenWelcomeState] = useState(
    () => localStorage.getItem(SEEN_KEY) === "1",
  );
  const splitSaveRef = useRef<number | null>(null);
  const splitHydratedRef = useRef(false);
  const sidebarDefaultAppliedRef = useRef(false);
  useKeyboardViewport();

  useEffect(() => {
    const media = window.matchMedia?.(NARROW);
    if (!media) return;
    const onChange = (event: MediaQueryListEvent) => {
      setNarrow(event.matches);
      setSinglePane(event.matches ? storedPane() : null);
      // The sidebar is an overlay on narrow screens; don't cover the pane.
      setSidebarOpen(!event.matches && localStorage.getItem(SIDEBAR_KEY) !== "0");
    };
    media.addEventListener("change", onChange);
    if (media.matches) setSinglePane(storedPane());
    return () => media.removeEventListener("change", onChange);
  }, []);

  // Apply the persisted split ratio once the server preferences have loaded.
  useEffect(() => {
    if (splitHydratedRef.current || !preferencesLoadedRef.current) return;
    splitHydratedRef.current = true;
    setSplitPctState(clampSplit(preferences.splitRatio * 100));
  }, [preferences.splitRatio, preferencesLoadedRef]);

  // Apply the sidebar default once, without overriding later manual toggles.
  useEffect(() => {
    if (!ready || sidebarDefaultAppliedRef.current) return;
    sidebarDefaultAppliedRef.current = true;
    if (narrow) return;
    if (preferences.sidebarDefault === "open") setSidebarOpen(true);
    else if (preferences.sidebarDefault === "closed") setSidebarOpen(false);
  }, [ready, narrow, preferences.sidebarDefault]);

  // The narrow-screen preference chooses the starting pane, or remembers it.
  useEffect(() => {
    if (!ready || !narrow) return;
    if (preferences.narrowBehaviour === "editor") setSinglePane("editor");
    else if (preferences.narrowBehaviour === "preview") setSinglePane("preview");
  }, [ready, narrow, preferences.narrowBehaviour]);

  useEffect(() => {
    if (narrow && singlePane) localStorage.setItem(PANE_KEY, singlePane);
  }, [narrow, singlePane]);

  const toggleSidebar = useCallback(() => {
    setSidebarOpen((open) => {
      // A finger's drawer comes and goes; it must not become the saved choice.
      if (!(isTouch() && isNarrow())) localStorage.setItem(SIDEBAR_KEY, open ? "0" : "1");
      return !open;
    });
  }, []);

  const setSplitPct = useCallback(
    (value: number) => {
      const clamped = clampSplit(value);
      setSplitPctState(clamped);
      if (splitSaveRef.current !== null) window.clearTimeout(splitSaveRef.current);
      splitSaveRef.current = window.setTimeout(() => {
        splitSaveRef.current = null;
        localStorage.setItem(SPLIT_KEY, String(clamped));
        updatePreferences({ splitRatio: clamped / 100 });
      }, 180);
    },
    [updatePreferences],
  );

  const setSeenWelcome = useCallback(() => {
    setSeenWelcomeState(true);
    localStorage.setItem(SEEN_KEY, "1");
  }, []);

  return {
    sidebarOpen, toggleSidebar, splitPct, setSplitPct, singlePane, setSinglePane, narrow,
    optionsOpen, setOptionsOpen, newChartOpen, setNewChartOpen, seenWelcome, setSeenWelcome,
    demosOpen, setDemosOpen,
  };
}
