/** Open tabs, and the localStorage draft slot that protects their unsaved text. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { TreeResponse } from "../api/types";
import type { Preferences } from "../preferences/schema";
import type { ShowToast } from "./toasts";
import type { Tab } from "./types";

const TABS_KEY = "chordc.tabs.v2";

/** A blank chart; the editor puts the cursor on the empty line under the section. */
export const NEW_CHART = `---
title: Untitled Chart
artist:
key:
---

: Verse
`;

type StoredTabs = { tabs: Tab[]; activeId: string | null };

export function isDirty(tab: Tab | null | undefined): boolean {
  if (!tab) return false;
  // An untouched demo sheet is nobody's work: closing it loses nothing.
  if (tab.sample && !tab.path && tab.source === tab.savedSource) return false;
  return tab.path === null || tab.source !== tab.savedSource || Boolean(tab.conflict);
}

let tabCounter = 0;
export function makeTab(
  path: string | null,
  name: string,
  source: string,
  revision?: string,
): Tab {
  tabCounter += 1;
  const id = `tab-${Date.now().toString(36)}-${tabCounter}`;
  return { id, path, name, source, savedSource: source, revision };
}

export function readJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

export function loadTabs(folder: string): StoredTabs {
  const key = `${TABS_KEY}:${folder}`;
  let saved = readJson<StoredTabs | null>(key, null);
  if (!saved) {
    const legacy = readJson<StoredTabs>(TABS_KEY, { tabs: [], activeId: null });
    // Old drafts have no folder identity, so recover them without a disk path.
    saved = {
      activeId: legacy.activeId,
      tabs: Array.isArray(legacy.tabs)
        ? legacy.tabs.filter((tab) => tab && typeof tab.source === "string")
            .map((tab) => ({ ...tab, path: null }))
        : [],
    };
    if (saved.tabs.length) {
      try {
        localStorage.setItem(key, JSON.stringify(saved));
        localStorage.removeItem(TABS_KEY);
      } catch { /* keep the original drafts if migration cannot be stored */ }
    }
  }
  if (!Array.isArray(saved.tabs)) return { tabs: [], activeId: null };
  return {
    tabs: saved.tabs.filter((tab) => tab && typeof tab.source === "string"),
    activeId: saved.activeId,
  };
}

export function useTabs(toast: ShowToast) {
  const [tabs, setTabsState] = useState<Tab[]>([]);
  const [activeId, setActiveIdState] = useState<string | null>(null);
  // Updated synchronously, so async saves, polls and flushes never see old text.
  const activeIdRef = useRef(activeId);
  const tabsRef = useRef(tabs);

  const setTabs = useCallback((next: Tab[] | ((prev: Tab[]) => Tab[])) => {
    tabsRef.current = typeof next === "function" ? next(tabsRef.current) : next;
    setTabsState(tabsRef.current);
  }, []);
  const setActiveId = useCallback((id: string | null) => {
    activeIdRef.current = id;
    setActiveIdState(id);
  }, []);

  const activeTab = useMemo(
    () => tabs.find((tab) => tab.id === activeId) ?? null,
    [tabs, activeId],
  );

  /** The active tab as of the last render, for callbacks and timers. */
  const currentTab = useCallback(
    () => tabsRef.current.find((tab) => tab.id === activeIdRef.current),
    [],
  );

  const patchTab = useCallback(
    (id: string, patch: Partial<Tab>) => {
      setTabs((prev) => prev.map((tab) => (tab.id === id ? { ...tab, ...patch } : tab)));
    },
    [setTabs],
  );

  const setSource = useCallback(
    (source: string) => {
      const id = activeIdRef.current;
      if (id) patchTab(id, { source });
    },
    [patchTab],
  );

  const acknowledgeRecovery = useCallback(
    (id: string) => patchTab(id, { recovered: false }),
    [patchTab],
  );

  const discardDraft = useCallback(
    (id: string) => {
      // A never-saved chart has nothing to go back to but the blank template.
      const found = tabsRef.current.find((tab) => tab.id === id);
      if (!found || found.path === null) return;
      if (!window.confirm(`Discard unsaved changes to ${found.name}?`)) return;
      setTabs((prev) =>
        prev.map((tab) =>
          tab.id === id ? { ...tab, source: tab.savedSource, recovered: false } : tab,
        ),
      );
      toast("Draft discarded", "info");
    },
    [setTabs, toast],
  );

  return {
    tabs, setTabs, activeId, setActiveId, activeTab, activeIdRef, tabsRef, currentTab,
    isDirty, patchTab, setSource, acknowledgeRecovery, discardDraft,
  };
}

export type TabsState = ReturnType<typeof useTabs>;

/** Continuous typing still writes a draft at least this often. */
const DRAFT_MAX_WAIT_MS = 5000;

/**
 * Draft slots (one per open tab/file) are written after the configured idle
 * delay, and at once when the page is hidden or unloaded.  Mode "off" writes
 * nothing at all.
 */
export function useDraftAutosave(
  { tabs, activeId, tabsRef, activeIdRef }: TabsState,
  ready: boolean,
  tree: TreeResponse | null,
  { autosave, autosaveDelayMs }: Preferences,
  toast: ShowToast,
) {
  /** Last local draft write per tab id, for the status bar. */
  const [lastDraftAt, setLastDraftAt] = useState<Record<string, number>>({});
  const pendingSinceRef = useRef<number | null>(null);
  const failedRef = useRef(false);
  const folder = ready && autosave !== "off" ? tree?.folder : undefined;

  const flushDrafts = useCallback(() => {
    if (folder === undefined || pendingSinceRef.current === null) return;
    const now = Date.now();
    const current = tabsRef.current;
    const payload = {
      activeId: activeIdRef.current,
      savedAt: now,
      tabs: current.map((tab) => ({
        id: tab.id,
        path: tab.path,
        name: tab.name,
        sample: tab.sample,
        source: tab.source,
        savedSource: tab.savedSource,
        revision: tab.revision,
        conflict: tab.conflict,
        overrides: tab.overrides,
        pdfStale: tab.pdfStale,
        draftSavedAt: tab.source !== tab.savedSource ? now : undefined,
      })),
    };
    try {
      localStorage.setItem(`${TABS_KEY}:${folder}`, JSON.stringify(payload));
    } catch {
      if (!failedRef.current) {
        toast("Drafts cannot be stored in this browser. Save your charts to keep them.", "warn");
      }
      failedRef.current = true;
      return;
    }
    failedRef.current = false;
    pendingSinceRef.current = null;
    setLastDraftAt(
      Object.fromEntries(current.filter(isDirty).map((tab) => [tab.id, now] as const)),
    );
  }, [folder, tabsRef, activeIdRef, toast]);

  useEffect(() => {
    if (folder === undefined) return;
    pendingSinceRef.current ??= Date.now();
    const delay = Math.max(250, autosaveDelayMs);
    const deadline = pendingSinceRef.current + Math.max(delay, DRAFT_MAX_WAIT_MS);
    const timer = window.setTimeout(
      flushDrafts,
      Math.max(0, Math.min(delay, deadline - Date.now())),
    );
    return () => window.clearTimeout(timer);
  }, [tabs, activeId, folder, autosaveDelayMs, flushDrafts]);

  useEffect(() => {
    const onHidden = () => {
      if (document.visibilityState === "hidden") flushDrafts();
    };
    window.addEventListener("pagehide", flushDrafts);
    document.addEventListener("visibilitychange", onHidden);
    return () => {
      window.removeEventListener("pagehide", flushDrafts);
      document.removeEventListener("visibilitychange", onHidden);
    };
  }, [flushDrafts]);

  /** For beforeunload: flush drafts, then say whether work would be lost. */
  const shouldWarnOnUnload = useCallback(() => {
    flushDrafts();
    if (autosave === "off" || failedRef.current) return tabsRef.current.some(isDirty);
    // Drafts are stored. In file mode a named chart may still be waiting for its save.
    return autosave === "file" && tabsRef.current.some((tab) => tab.path !== null && isDirty(tab));
  }, [autosave, flushDrafts, tabsRef]);

  return { lastDraftAt, shouldWarnOnUnload };
}
