/** Initial load: folder, vocabulary, preferences, then the drafts to restore. */
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "../api/client";
import { reconcile } from "../autosave/autosave";
import type { OptionValues, TreeResponse, Vocabulary } from "../api/types";
import { readDisk } from "./disk";
import type { PreferencesState } from "./preferences";
import { loadTabs, readJson, type TabsState } from "./tabs";
import type { ShowToast } from "./toasts";
import type { Tab } from "./types";

const OPTIONS_KEY = "chordc.options.v2";

export function useBootstrap(
  { setTabs, setActiveId }: TabsState,
  { hydratePreferences, preferencesRef, updatePreferences }: PreferencesState,
  toast: ShowToast,
) {
  const [ready, setReady] = useState(false);
  const [fatal, setFatal] = useState<string | null>(null);
  /** HTTP status behind `fatal`; 401 means Google wants a new sign-in. */
  const [fatalStatus, setFatalStatus] = useState(0);
  const [reloadKey, setReloadKey] = useState(0);
  const [tree, setTree] = useState<TreeResponse | null>(null);
  const [vocabulary, setVocabulary] = useState<Vocabulary | null>(null);
  const legacyOptionsRef = useRef<OptionValues>(readJson(OPTIONS_KEY, {}));
  const legacyMigratedRef = useRef(false);

  useEffect(() => {
    let alive = true;
    const show = (tabs: Tab[], activeId: string | null) => {
      setTabs(tabs);
      setActiveId(activeId);
    };
    (async () => {
      setFatal(null);
      setReady(false);
      try {
        const [treeData, vocab, preferenceData] = await Promise.all([
          api.tree(),
          api.vocabulary(),
          api.preferences().catch(() => null),
        ]);
        if (!alive) return;
        setTree(treeData);
        setVocabulary(vocab);
        hydratePreferences(preferenceData);
        const restored =
          preferencesRef.current.autosave === "off"
            ? { tabs: [], activeId: null }
            : loadTabs(treeData.folder);
        if (restored.tabs.length) {
          // Drafts never overwrite newer disk text; unreadable files keep the draft.
          const tabs = await Promise.all(
            restored.tabs.map(async (stored) => {
              const tab = stored.conflict
                ? { ...stored, conflict: { revision: stored.conflict.revision } }
                : stored;
              const disk = tab.path ? await readDisk(tab.path) : undefined;
              const next = disk === undefined ? tab : { ...tab, ...reconcile(tab, disk) };
              return { ...next, recovered: next.source !== next.savedSource };
            }),
          );
          if (!alive) return;
          show(tabs, (tabs.find((tab) => tab.id === restored.activeId) || tabs[0]).id);
          if (tabs.some((tab) => tab.recovered)) {
            toast("Recovered an unsaved draft from your last session", "warn");
          }
        } else {
          // Nothing to restore: no tab at all, and the library rather than an empty editor.
          show([], null);
          if (!window.location.hash) window.location.replace("#/home");
        }
        setReady(true);
      } catch (error) {
        if (!alive) return;
        setFatalStatus(error instanceof ApiError ? error.status : 0);
        setFatal(error instanceof Error ? error.message : "Could not reach the editor server.");
      }
    })();
    return () => {
      alive = false;
    };
    // reloadKey intentionally re-runs the bootstrap
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reloadKey]);

  // One-time import of the old global options object into chartDefaults.
  useEffect(() => {
    if (!ready || legacyMigratedRef.current) return;
    legacyMigratedRef.current = true;
    const legacy = legacyOptionsRef.current;
    if (!legacy || Object.keys(legacy).length === 0) return;
    updatePreferences({
      chartDefaults: { ...preferencesRef.current.chartDefaults, ...legacy },
    });
    localStorage.removeItem(OPTIONS_KEY);
  }, [ready, updatePreferences, preferencesRef]);

  const retry = useCallback(() => setReloadKey((key) => key + 1), []);

  return { ready, fatal, fatalStatus, retry, tree, setTree, vocabulary };
}
