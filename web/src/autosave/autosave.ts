/**
 * Pure autosave rules and time formatting.  Kept free of React and browser
 * APIs so the behaviour can be unit tested.
 */

import type { Tab } from "../app/types";
import type { AutosaveMode } from "../preferences/schema";

export type AutosaveCandidate = {
  path: string | null;
  source: string;
  savedSource: string;
};

/** A chart with no content must never replace one on disk. */
export function isBlankSource(source: string): boolean {
  return source.trim().length === 0;
}

export function shouldAutosaveToFile(
  mode: AutosaveMode,
  tab: AutosaveCandidate | null | undefined,
): boolean {
  if (mode !== "file" || !tab || !tab.path) return false;
  if (tab.source === tab.savedSource) return false;
  return !isBlankSource(tab.source);
}

/** Short relative age used by the recovery banner and the status bar. */
export function describeDraftAge(updatedAt: number, now: number = Date.now()): string {
  const seconds = Math.max(0, Math.round((now - updatedAt) / 1000));
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 45) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 22) return `${hours} hr ago`;
  const days = Math.round(hours / 24);
  if (days < 7) return days === 1 ? "yesterday" : `${days} days ago`;
  return new Date(updatedAt).toLocaleDateString();
}

export type DiskFile = { source: string; revision: string };

/**
 * How a named tab should change given what is on disk now (`null`: deleted).
 * Returns null when nothing changes.  Never replaces unsaved text.
 */
export function reconcile(tab: Tab, disk: DiskFile | null): Partial<Tab> | null {
  let patch: Partial<Tab>;
  if (!disk) {
    patch = tab.conflict?.revision === null ? {} : { conflict: { revision: null } };
  } else if (disk.source === tab.source || tab.source === tab.savedSource) {
    patch = {
      source: disk.source,
      savedSource: disk.source,
      revision: disk.revision,
      conflict: undefined,
    };
  } else if (disk.source === tab.savedSource) {
    patch = { revision: disk.revision, conflict: undefined };
  } else {
    patch =
      tab.conflict?.revision === disk.revision ? {} : { conflict: { revision: disk.revision } };
  }
  const changes = Object.entries(patch).some(([key, value]) => tab[key as keyof Tab] !== value);
  return changes ? patch : null;
}
