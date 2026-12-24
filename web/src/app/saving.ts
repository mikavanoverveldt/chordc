/** Writing tabs to disk: manual save, save as and file-mode autosave. */
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "../api/client";
import { shouldAutosaveToFile } from "../autosave/autosave";
import { parseFrontMatter } from "../lib/frontmatter";
import { isTouch } from "../lib/touch";
import { titleStem } from "../lib/utils";
import { compileOptionsFor } from "./compile";
import type { PreferencesState } from "./preferences";
import type { TabsState } from "./tabs";
import { errorMessage, type ShowToast } from "./toasts";
import type { Tab } from "./types";

/** Where to write, when not simply "my own file, if unchanged". */
type Target = { path: string; base?: string };

/** A typed name as a chart path: with an extension, "/" meaning only existing folders. */
async function chartPath(name: string): Promise<string> {
  let parts = name.trim().split(/[\\/]/);
  if (parts.length > 1) {
    const folders = new Map(
      (await api.tree()).entries
        .filter((entry) => entry.kind === "folder")
        .map((entry) => [entry.path.toLowerCase(), entry.path]),
    );
    let depth = parts.length - 1;
    while (depth && !folders.has(parts.slice(0, depth).join("/").toLowerCase())) depth -= 1;
    const rest = parts.slice(depth).join("-");
    parts = depth ? [folders.get(parts.slice(0, depth).join("/").toLowerCase())!, rest] : [rest];
  }
  const path = parts.join("/");
  return /\.(txt|text|chord|chart|crd|chords|sheet)$/i.test(path) ? path : `${path}.txt`;
}

/** What the save prompt starts with: the file itself, else the chart's title. */
function suggestedName(tab: Tab): string {
  if (tab.path) return tab.path;
  const stem = titleStem(parseFrontMatter(tab.source).fields.title ?? "");
  return stem ? `${stem}.txt` : tab.name;
}

export function useSaving(
  ready: boolean,
  { tabs, tabsRef, currentTab, patchTab }: TabsState,
  { preferences, preferencesRef, updatePreferences }: PreferencesState,
  refreshTree: (silent?: boolean) => Promise<void>,
  toast: ShowToast,
  inDrive: boolean,
) {
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved">("idle");
  const tailRef = useRef<Promise<unknown>>(Promise.resolve());
  const failingRef = useRef(new Set<string>());

  /** Saves and disk checks take turns, so none ever acts on a stale revision. */
  const inTurn = useCallback(<T,>(job: () => Promise<T>): Promise<T> => {
    const run = tailRef.current.then(job);
    tailRef.current = run.catch(() => undefined);
    return run;
  }, []);

  /** Resolves to the written path, or null if nothing was written. */
  const write = useCallback(
    (id: string, to?: Target, auto = false) =>
      inTurn(async () => {
        // A pending rename or delete decides which path this tab has.
        await api.settled();
        const tab = tabsRef.current.find((item) => item.id === id);
        if (!tab || (auto && (tab.conflict || !shouldAutosaveToFile("file", tab)))) return null;
        const path = to?.path ?? tab.path;
        if (!path) return null;
        const find = () => {
          const now = tabsRef.current.find((item) => item.id === id);
          return now && now.path === tab.path ? now : undefined;
        };
        setSaveState("saving");
        try {
          // "" matches no file: an unknown revision conflicts instead of overwriting.
          const pdf =
            inDrive && !auto && preferencesRef.current.drivePdf
              ? { options: compileOptionsFor(tab, preferencesRef.current), pdf: true as const }
              : undefined;
          const result = await api.writeFile(
            path,
            tab.source,
            to ? to.base : (tab.revision ?? ""),
            ...(pdf ? [pdf] : []),
          );
          setSaveState("saved");
          window.setTimeout(() => setSaveState("idle"), 1700);
          const now = find();
          if (!now) return result.path;
          const overrides = now.path
            ? preferencesRef.current.chartOverrides[now.path]
            : now.overrides;
          if (result.path !== now.path && overrides && Object.keys(overrides).length > 0) {
            updatePreferences({
              chartOverrides: {
                ...preferencesRef.current.chartOverrides,
                [result.path]: overrides,
              },
            });
          }
          // Only savedSource is patched: text typed during the write stays dirty.
          patchTab(id, {
            path: result.path,
            name: result.path,
            savedSource: tab.source,
            revision: result.revision,
            conflict: undefined,
            recovered: false,
            savedAt: Date.now(),
            pdfStale: inDrive && !pdf ? true : undefined,
            overrides: undefined,
          });
          return result.path;
        } catch (error) {
          setSaveState("idle");
          if (!(error instanceof ApiError && error.status === 409 && path === tab.path)) {
            throw error;
          }
          if (find()) patchTab(id, { conflict: { revision: error.revision ?? null } });
          return null;
        }
      }),
    [inDrive, inTurn, patchTab, preferencesRef, tabsRef, updatePreferences],
  );

  /**
   * A closed tab whose chart changed since its PDF saves its stored text once
   * more.  The base revision means newer text in Drive is never overwritten.
   */
  const pdfOnClose = useCallback(
    (tab: Tab) => {
      const { path, savedSource, revision, conflict } = tab;
      if (!inDrive || !preferencesRef.current.drivePdf || !tab.pdfStale) return;
      if (!path || conflict || !savedSource.trim()) return;
      const options = compileOptionsFor({ ...tab, source: savedSource }, preferencesRef.current);
      inTurn(() =>
        api.writeFile(path, savedSource, revision ?? "", { options, pdf: true }),
      ).catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 409) return;
        toast(`Could not update the PDF of ${path}: ${errorMessage(error)}`, "error");
      });
    },
    [inDrive, inTurn, preferencesRef, toast],
  );

  const saveNow = useCallback(
    async (id: string, to?: Target) => {
      try {
        const path = await write(id, to);
        if (path === null) return;
        toast(`Saved ${path}`, "success");
        await refreshTree(true);
      } catch (error) {
        toast("Save failed: " + errorMessage(error), "error");
      }
    },
    [refreshTree, toast, write],
  );

  const saveAs = useCallback(
    async (name?: string) => {
      const tab = currentTab();
      if (!tab) return;
      const typed = name || window.prompt("Save chart as:", suggestedName(tab));
      if (!typed?.trim()) return;
      let target = typed;
      if (typed !== tab.path) {
        try {
          target = await chartPath(typed);
        } catch (error) {
          toast("Save failed: " + errorMessage(error), "error");
          return;
        }
      }
      if (target === tab.path && !tab.conflict) return saveNow(tab.id);
      let base: string | undefined;
      try {
        const existing = await api.readFile(target);
        if (!window.confirm(`${existing.path} already exists. Overwrite it?`)) return;
        base = existing.revision;
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 404)) {
          toast("Save failed: " + errorMessage(error), "error");
          return;
        }
      }
      await saveNow(tab.id, { path: target, base });
    },
    [currentTab, saveNow, toast],
  );

  const save = useCallback(async () => {
    const tab = currentTab();
    if (!tab) return;
    // Saving a conflicted tab brings the choices back.
    if (tab.conflict) patchTab(tab.id, { conflict: { revision: tab.conflict.revision } });
    else if (tab.path) await saveNow(tab.id);
    else await saveAs();
  }, [currentTab, patchTab, saveAs, saveNow]);

  const autosave = useCallback(
    (candidates: Tab[]) => {
      for (const { id, name } of candidates) {
        write(id, undefined, true).then(
          () => failingRef.current.delete(id),
          (error: unknown) => {
            if (!failingRef.current.has(id)) {
              toast(`Autosave of ${name} failed: ${errorMessage(error)}`, "error");
            }
            failingRef.current.add(id);
          },
        );
      }
    },
    [toast, write],
  );

  // File mode writes dirty, named, non-blank tabs to disk after the idle
  // delay.  Scratch tabs, blank and conflicted ones are left to the local draft.
  useEffect(() => {
    if (!ready || preferences.autosave !== "file") return;
    const candidates = tabs.filter(
      (tab) => !tab.conflict && shouldAutosaveToFile("file", tab),
    );
    if (candidates.length === 0) return;
    const timer = window.setTimeout(() => autosave(candidates), preferences.autosaveDelayMs);
    return () => window.clearTimeout(timer);
  }, [tabs, ready, preferences.autosave, preferences.autosaveDelayMs, autosave]);

  // A phone may suspend or kill a hidden page before that delay ends.
  useEffect(() => {
    if (!ready || preferences.autosave !== "file") return;
    const onHidden = () => {
      if (!isTouch() || document.visibilityState !== "hidden") return;
      autosave(tabsRef.current.filter((tab) => !tab.conflict && shouldAutosaveToFile("file", tab)));
    };
    document.addEventListener("visibilitychange", onHidden);
    return () => document.removeEventListener("visibilitychange", onHidden);
  }, [ready, preferences.autosave, autosave, tabsRef]);

  return { saveState, save, saveAs, saveNow, inTurn, pdfOnClose };
}

export type SavingState = ReturnType<typeof useSaving>;
