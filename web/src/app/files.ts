/** Opening and closing tabs, and create/rename/delete in the folder. */
import { useCallback, useRef } from "react";
import { api } from "../api/client";
import type { TreeResponse } from "../api/types";
import { demoIndex, type Demo } from "../lib/demos";
import { fileStem, titleStem, uniqueName } from "../lib/utils";
import { movePlayed } from "../lib/recentlyPlayed";
import type { PreferencesState } from "./preferences";
import { NEW_CHART, isDirty, makeTab, type TabsState } from "./tabs";
import { errorMessage, type ShowToast } from "./toasts";
import type { Tab } from "./types";

/** True when `value` is `path` itself or lives inside that folder. */
const isWithin = (value: string, path: string) =>
  value === path || value.startsWith(path + "/");

export function useFiles(
  { setTabs, setActiveId, activeIdRef, tabsRef, currentTab }: TabsState,
  { preferencesRef, updatePreferences }: PreferencesState,
  setTree: (tree: TreeResponse) => void,
  clearPreview: () => void,
  toast: ShowToast,
  tree: TreeResponse | null,
) {
  const inDrive = tree?.storage === "drive";

  const refreshTree = useCallback(
    async (silent = false) => {
      try {
        setTree(await api.tree());
        if (!silent) toast(inDrive ? "Refreshed from Google Drive" : "Folder refreshed", "info");
      } catch (error) {
        const what = inDrive ? "from Google Drive" : "the folder";
        toast(`Could not refresh ${what}: ${errorMessage(error)}`, "error");
      }
    },
    [inDrive, setTree, toast],
  );

  /**
   * With autosave off nothing is retained outside the open tab, so opening a
   * different chart asks first.  Draft/file modes keep the work in the tab.
   */
  const confirmSwitch = useCallback((): boolean => {
    if (preferencesRef.current.autosave !== "off") return true;
    const current = currentTab();
    if (!current || !isDirty(current)) return true;
    return window.confirm(
      `“${current.name}” has unsaved changes and autosave is off. Continue without saving?`,
    );
  }, [currentTab, preferencesRef]);

  /** Reads in flight: a double-click must not make two tabs for one file. */
  const openingRef = useRef(new Map<string, Promise<boolean>>());

  const openFile = useCallback(
    async (path: string): Promise<boolean> => {
      const existing = tabsRef.current.find((tab) => tab.path === path);
      if (existing) {
        if (existing.id !== activeIdRef.current && !confirmSwitch()) return false;
        setActiveId(existing.id);
        return true;
      }
      const pending = openingRef.current.get(path);
      if (pending) return pending;
      if (!confirmSwitch()) return false;
      const opening = (async () => {
        try {
          const file = await api.readFile(path);
          const tab = makeTab(file.path, file.path, file.source, file.revision);
          setTabs((prev) => [...prev, tab]);
          setActiveId(tab.id);
          return true;
        } catch (error) {
          toast(error instanceof Error ? error.message : "Could not open the file", "error");
          return false;
        } finally {
          openingRef.current.delete(path);
        }
      })();
      openingRef.current.set(path, opening);
      return opening;
    },
    [activeIdRef, confirmSwitch, setActiveId, setTabs, tabsRef, toast],
  );

  const showNew = useCallback(
    (tab: Tab) => {
      setTabs((prev) => [...prev, tab]);
      setActiveId(tab.id);
      clearPreview();
    },
    [clearPreview, setActiveId, setTabs],
  );

  /** Names being created, so two quick requests cannot pick the same one. */
  const creatingRef = useRef(new Set<string>());

  /** A new chart is a file from the start: listed at once, and covered by autosave. */
  const createChart = useCallback(
    async (source: string, name: string, folder: string) => {
      const stem = (folder && `${folder}/`) + fileStem(name);
      let paths = tree?.entries.map((entry) => entry.path) ?? [];
      const claimed: string[] = [];
      let wanted = "";
      let created: string | null = null;
      try {
        while (!created) {
          wanted = uniqueName(
            [...paths, ...tabsRef.current.map((tab) => tab.name), ...creatingRef.current],
            stem,
          );
          creatingRef.current.add(wanted);
          claimed.push(wanted);
          try {
            created = (await api.create(wanted, source)).path;
          } catch (error) {
            // The name may have been taken since we looked; the server never overwrites.
            const now = await api.tree().catch(() => null);
            paths = now?.entries.map((entry) => entry.path) ?? [];
            const lower = wanted.toLowerCase();
            if (claimed.length > 2 || !paths.some((path) => path.toLowerCase() === lower)) {
              throw error;
            }
          }
        }
        const file = await api.readFile(created);
        showNew(makeTab(file.path, file.path, file.source, file.revision));
        await refreshTree(true);
      } catch (error) {
        if (created) {
          toast(`Created ${created}, but could not open it: ${errorMessage(error)}`, "error");
          await refreshTree(true);
        } else {
          showNew(makeTab(null, wanted, source));
          const where = inDrive ? "Google Drive" : "the folder";
          toast(
            `Could not create in ${where}, kept as an unsaved tab: ${errorMessage(error)}`,
            "error",
          );
        }
      } finally {
        for (const path of claimed) creatingRef.current.delete(path);
      }
    },
    [inDrive, refreshTree, showNew, tabsRef, toast, tree],
  );

  const newTab = useCallback(
    (source?: string, name?: string, folder = "") => {
      if (!confirmSwitch()) return;
      void createChart(source ?? NEW_CHART, name || "untitled.txt", folder);
    },
    [confirmSwitch, createChart],
  );

  /** A demo sheet is only a tab until it is saved, wherever the library is. */
  const openDemo = useCallback(
    (demo: Demo, step = false): boolean => {
      const open = tabsRef.current.find(
        (tab) => tab.sample && !tab.path && tab.source === demo.source,
      );
      if (open && open.id === activeIdRef.current) return true;
      if (!confirmSwitch()) return false;
      // Stepping through the demos leaves no trail: an untouched one makes way.
      const current = currentTab();
      const drop = step && current && demoIndex(current) >= 0 && !isDirty(current)
        ? current.id
        : undefined;
      const others = tabsRef.current.filter((tab) => tab.id !== drop);
      let tab: Tab;
      if (open) {
        // A new id forgets the old cursor and scroll position: stepping starts at the top.
        tab = step ? { ...open, id: makeTab(null, open.name, "").id } : open;
      } else {
        const name = uniqueName(others.map((item) => item.name), titleStem(demo.title));
        tab = { ...makeTab(null, name, demo.source), sample: true, overrides: demo.options };
      }
      const slot = open?.id ?? drop;
      setTabs((prev) => {
        if (!slot) return [...prev, tab];
        return (open ? prev.filter((item) => item.id !== drop) : prev)
          .map((item) => (item.id === slot ? tab : item));
      });
      setActiveId(tab.id);
      clearPreview();
      return true;
    },
    [activeIdRef, clearPreview, confirmSwitch, currentTab, setActiveId, setTabs, tabsRef],
  );

  const closeTab = useCallback(
    (id: string, force = false) => {
      const tab = tabsRef.current.find((item) => item.id === id);
      if (!tab) return;
      if (!force && isDirty(tab) && !window.confirm(`Discard unsaved changes to ${tab.name}?`)) {
        return;
      }
      const wasActive = activeIdRef.current === id;
      setTabs((prev) => {
        const index = prev.findIndex((item) => item.id === id);
        const next = prev.filter((item) => item.id !== id);
        if (activeIdRef.current === id) {
          const neighbour = next[Math.min(index, next.length - 1)];
          setActiveId(neighbour ? neighbour.id : null);
        }
        return next;
      });
      if (wasActive) clearPreview();
    },
    [activeIdRef, clearPreview, setActiveId, setTabs, tabsRef],
  );

  const activateTab = useCallback(
    (id: string) => {
      if (id !== activeIdRef.current) clearPreview();
      setActiveId(id);
    },
    [activeIdRef, clearPreview, setActiveId],
  );

  /** Re-key chart overrides; `mapped` returns null to drop an entry. */
  const remapOverrides = useCallback(
    (mapped: (key: string) => string | null) => {
      let changed = false;
      const next: Record<string, Record<string, unknown>> = {};
      for (const [key, value] of Object.entries(preferencesRef.current.chartOverrides)) {
        const nextKey = mapped(key);
        if (nextKey !== key) changed = true;
        if (nextKey !== null) next[nextKey] = value;
      }
      if (changed) updatePreferences({ chartOverrides: next });
    },
    [preferencesRef, updatePreferences],
  );

  /** Update the paths of open tabs and chart overrides after a server move. */
  const followPaths = useCallback(
    (moves: Array<{ from: string; to: string }>) => {
      if (!moves.length) return;
      const mapped = (value: string) => {
        const move = moves.find((item) => isWithin(value, item.from));
        return move ? move.to + value.slice(move.from.length) : value;
      };
      remapOverrides(mapped);
      movePlayed(tree?.folder, mapped);
      setTabs((prev) =>
        prev.map((tab) => {
          if (!tab.path) return tab;
          const next = mapped(tab.path);
          if (next === tab.path) return tab;
          // A "deleted" conflict raised mid-move is moot: the file is at `next`.
          const conflict = tab.conflict?.revision === null ? undefined : tab.conflict;
          return { ...tab, path: next, name: next, conflict };
        }),
      );
    },
    [remapOverrides, setTabs, tree?.folder],
  );

  /**
   * Close tabs, drafts and overrides for paths that no longer exist.  A tab
   * edited since the delete was `confirmed` (the tabs at that moment) stays
   * open, as a chart deleted outside.
   */
  const forgetPaths = useCallback(
    (paths: string[], confirmed: Tab[]) => {
      if (!paths.length) return;
      const gone = (value: string) => paths.some((path) => isWithin(value, path));
      const kept = new Set<string>();
      const next = tabsRef.current.flatMap((tab) => {
        if (!tab.path || !gone(tab.path)) return [tab];
        const before = confirmed.find((item) => item.id === tab.id);
        if (!before || before.source === tab.source) return [];
        kept.add(tab.path);
        return [{ ...tab, conflict: { revision: null } }];
      });
      remapOverrides((key) => (gone(key) && !kept.has(key) ? null : key));
      setTabs(next);
      if (activeIdRef.current && !next.some((tab) => tab.id === activeIdRef.current)) {
        setActiveId(next.length ? next[next.length - 1].id : null);
        clearPreview();
      }
    },
    [activeIdRef, clearPreview, remapOverrides, setActiveId, setTabs, tabsRef],
  );

  const createEntry = useCallback(
    async (name: string, source = "", folder = false) => {
      try {
        const result = await api.create(name, source, folder);
        await refreshTree(true);
        if (result.kind === "file" && !folder) await openFile(result.path);
        toast(folder ? `Created folder ${name}` : `Created ${result.path}`, "success");
      } catch (error) {
        toast("Could not create: " + errorMessage(error), "error");
      }
    },
    [openFile, refreshTree, toast],
  );

  const renameEntry = useCallback(
    async (path: string, refresh?: (renamed: string) => Promise<void>) => {
      const wanted = window.prompt("Rename to:", path);
      if (!wanted || wanted === path) return;
      try {
        const result = await api.rename(path, wanted);
        followPaths([{ from: path, to: result.path }]);
        await (refresh ? refresh(result.path) : refreshTree(true));
        toast(`Renamed to ${result.path}`, "success");
      } catch (error) {
        toast("Rename failed: " + errorMessage(error), "error");
      }
    },
    [followPaths, refreshTree, toast],
  );

  const restore = useCallback(
    async (trashId: string, refresh: () => Promise<void>) => {
      try {
        const { restored } = await api.restore(trashId);
        await refresh();
        toast(`Restored ${restored.map((item) => item.path).join(", ")}`, "success");
      } catch (error) {
        toast("Restore failed: " + errorMessage(error), "error");
      }
    },
    [toast],
  );

  const deleteEntry = useCallback(
    async (path: string, after?: () => Promise<void>) => {
      const refresh = after ?? (() => refreshTree(true));
      const unsaved = tabsRef.current.some(
        (tab) => tab.path && isWithin(tab.path, path) && isDirty(tab),
      );
      const warning = unsaved ? " Unsaved changes in open tabs will be lost." : "";
      // Google only shows chordc its own files, but trashes the whole folder.
      const folder = tree?.entries.some((entry) => entry.path === path && entry.kind === "folder");
      const trash = !inDrive
        ? ""
        : folder
          ? " The whole folder goes to Google Drive's trash, including any files in it that chordc cannot see."
          : " It goes to Google Drive's trash.";
      const question = `Delete ${path}? You can undo this for a few seconds.${trash}${warning}`;
      if (!window.confirm(question)) return;
      const confirmed = tabsRef.current;
      try {
        const result = await api.remove(path);
        forgetPaths([path], confirmed);
        await refresh();
        const trashId = result.trash_id;
        const undo = trashId
          ? { label: "Undo", run: () => void restore(trashId, refresh) }
          : undefined;
        toast(`Deleted ${path}`, "success", undo);
      } catch (error) {
        toast("Delete failed: " + errorMessage(error), "error");
      }
    },
    [forgetPaths, inDrive, refreshTree, restore, tabsRef, toast, tree],
  );

  return {
    refreshTree, openFile, newTab, openDemo, closeTab, activateTab,
    followPaths, forgetPaths, createEntry, renameEntry, deleteEntry,
  };
}
