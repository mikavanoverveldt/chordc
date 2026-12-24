import {
  PREFERENCES_STORAGE_KEY,
  normalizePreferences,
  type Preferences,
} from "./schema";

export function readPreferencesMirror(): Preferences | null {
  try {
    const raw = localStorage.getItem(PREFERENCES_STORAGE_KEY);
    if (!raw) return null;
    return normalizePreferences(JSON.parse(raw)).preferences;
  } catch {
    return null;
  }
}

export function writePreferencesMirror(preferences: Preferences): void {
  try {
    localStorage.setItem(PREFERENCES_STORAGE_KEY, JSON.stringify(preferences));
  } catch {
    /* quota/private mode: the server copy still works */
  }
}

export function clearPreferencesMirror(): void {
  try {
    localStorage.removeItem(PREFERENCES_STORAGE_KEY);
  } catch {
    /* ignore */
  }
}

/** Old editor-v2 keys used before the preferences store existed. */
export function migrateLegacyPreferences(): Preferences | null {
  const mirror = readPreferencesMirror();
  if (mirror) return mirror;
  try {
    const theme = localStorage.getItem("chordc.theme");
    const split = Number(localStorage.getItem("chordc.split"));
    if (!theme && !Number.isFinite(split)) return null;
    const { preferences } = normalizePreferences({
      theme: theme || "system",
      splitRatio: Number.isFinite(split) ? Math.max(0.2, Math.min(0.8, split / 100)) : 0.5,
    });
    writePreferencesMirror(preferences);
    return preferences;
  } catch {
    return null;
  }
}
