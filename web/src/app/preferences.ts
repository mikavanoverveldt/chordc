/** Preferences: browser mirror, server file, theme and chart-option defaults. */
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { browserHost } from "../lib/host";
import type { PreferencesResponse } from "../api/types";
import {
  DEFAULT_PREFERENCES,
  clonePreferences,
  mergePreferences,
  normalizePreferences,
  resolvedBase,
  type PreferenceIssue,
  type Preferences,
} from "../preferences/schema";
import { migrateLegacyPreferences, writePreferencesMirror } from "../preferences/storage";
import { applyTheme } from "../preferences/theme";
import { isTouch } from "../lib/touch";
import type { ShowToast } from "./toasts";
import type { Theme } from "./types";

const asRecord = (value: Preferences) => value as unknown as Record<string, unknown>;

export function usePreferences(toast: ShowToast) {
  const [preferences, setPreferencesState] = useState<Preferences>(
    () => migrateLegacyPreferences() ?? clonePreferences(DEFAULT_PREFERENCES),
  );
  const [preferenceIssues, setPreferenceIssues] = useState<PreferenceIssue[]>([]);
  const [systemDark, setSystemDark] = useState(
    () => window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false,
  );
  const preferencesRef = useRef(preferences);
  const preferencesLoadedRef = useRef(false);
  const saveTimerRef = useRef<number | null>(null);

  useEffect(() => {
    preferencesRef.current = preferences;
  }, [preferences]);

  useEffect(() => {
    const media = window.matchMedia?.("(prefers-color-scheme: dark)");
    if (!media) return;
    const onChange = (event: MediaQueryListEvent) => setSystemDark(event.matches);
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, []);

  useEffect(() => {
    applyTheme(preferences, systemDark);
  }, [preferences, systemDark]);

  // Mirror instantly, persist to the server after a short idle period.
  useEffect(() => {
    writePreferencesMirror(preferences);
    if (!preferencesLoadedRef.current) return;
    if (saveTimerRef.current !== null) window.clearTimeout(saveTimerRef.current);
    saveTimerRef.current = window.setTimeout(() => {
      saveTimerRef.current = null;
      void api
        .savePreferences(asRecord(preferences))
        .then((result) => setPreferenceIssues(result.issues || []))
        .catch(() => toast(
          browserHost ? "Preferences could not be saved" : "Preferences could not be saved to chordc-editor.json",
          "warn",
        ));
    }, browserHost ? 0 : 450); // at once: the leave warning then covers it
  }, [preferences, toast]);

  useEffect(() => {
    const flush = () => {
      if (!preferencesLoadedRef.current) return;
      try {
        const token = document.querySelector<HTMLMetaElement>('meta[name="chordc-token"]');
        if (!token?.content) return;
        void fetch("/api/preferences", {
          method: "PUT",
          keepalive: true,
          credentials: "same-origin",
          headers: {
            "Content-Type": "application/json",
            "X-Chordc-Token": token.content,
          },
          body: JSON.stringify({ preferences: preferencesRef.current }),
        });
      } catch {
        /* best effort on unload */
      }
    };
    // A phone may kill a hidden page without ever firing pagehide.
    const onHidden = () => {
      if (isTouch() && document.visibilityState === "hidden") flush();
    };
    window.addEventListener("pagehide", flush);
    document.addEventListener("visibilitychange", onHidden);
    return () => {
      window.removeEventListener("pagehide", flush);
      document.removeEventListener("visibilitychange", onHidden);
    };
  }, []);

  /** Adopt what the server returned at startup (null if it could not be read). */
  const hydratePreferences = useCallback(
    (data: PreferencesResponse | null) => {
      if (data?.preferences) {
        const normalized = normalizePreferences(data.preferences);
        setPreferenceIssues(normalized.issues);
        if (data.exists) {
          setPreferencesState(normalized.preferences);
          preferencesRef.current = normalized.preferences;
        } else {
          // No file yet: keep the local mirror (or defaults) and create it.
          void api.savePreferences(asRecord(preferencesRef.current)).catch(() => undefined);
        }
        if (normalized.issues.length) {
          toast(
            `${browserHost ? "Saved preferences" : "chordc-editor.json"} had invalid values; defaults were applied for those keys.`,
            "warn",
          );
        }
      } else {
        toast("Could not load preferences; using the browser copy.", "warn");
      }
      preferencesLoadedRef.current = true;
    },
    [toast],
  );

  const setPreferences = useCallback((next: Preferences) => {
    setPreferencesState(normalizePreferences(next).preferences);
  }, []);

  const updatePreferences = useCallback((patch: Partial<Preferences>) => {
    setPreferencesState((prev) => mergePreferences(prev, patch));
  }, []);

  const resetPreferences = useCallback(() => {
    setPreferencesState(clonePreferences(DEFAULT_PREFERENCES));
    setPreferenceIssues([]);
  }, []);

  const setTheme = useCallback(
    (next: Theme) => updatePreferences({ theme: next }),
    [updatePreferences],
  );

  const setChartDefault = useCallback(
    (name: string, value: unknown) => {
      updatePreferences({
        chartDefaults: { ...preferencesRef.current.chartDefaults, [name]: value },
      });
    },
    [updatePreferences],
  );

  const resetChartDefaults = useCallback(
    (names?: string[]) => {
      const next = names ? { ...preferencesRef.current.chartDefaults } : {};
      for (const name of names ?? []) delete next[name];
      updatePreferences({ chartDefaults: next });
    },
    [updatePreferences],
  );

  const resetChartDefault = useCallback(
    (name: string) => resetChartDefaults([name]),
    [resetChartDefaults],
  );

  return {
    preferences, preferenceIssues, preferencesPath: "chordc-editor.json",
    theme: preferences.theme, resolvedTheme: resolvedBase(preferences, systemDark),
    preferencesRef, preferencesLoadedRef, hydratePreferences,
    setPreferences, updatePreferences, resetPreferences, setTheme,
    setChartDefault, resetChartDefault, resetChartDefaults,
  };
}

export type PreferencesState = ReturnType<typeof usePreferences>;
