/** Per-device reading options of the song viewer, and what an entry of its View menu is. */
import { useCallback, useMemo, useSyncExternalStore, type ComponentType, type RefObject } from "react";
import type { OptionValues } from "../api/types";
import type { useEditor } from "../app/store";
import type { SongViewerProps } from "./SongViewer";
import type { useSong } from "./useSong";

/** What the viewer hands to an item: its own props, the song, and the sheet. */
export type ViewContext = SongViewerProps & {
  song: ReturnType<typeof useSong>;
  /** The scrolling box that holds the pages. */
  scroller: RefObject<HTMLDivElement | null>;
  toast: ReturnType<typeof useEditor>["toast"];
};

export type ViewItem = {
  /** Unique; for a toggle or choice also the option's name in `useViewOption`. */
  id: string;
  label: string;
  /** One lower-case key. Space, arrows, Page keys, + = - and 0 are the viewer's own. */
  shortcut?: string;
  /** Left out, the item is always there. */
  when?: (view: ViewContext) => boolean;
  /** The feature's own code, mounted over the sheet area for as long as `when` holds. */
  Part?: ComponentType<ViewContext>;
} & (
  | {
      type: "toggle"; // off by default: useViewOption(id, false)
      compile?: (on: boolean, options: OptionValues) => OptionValues;
    }
  | {
      type: "choice"; // the first is the default
      choices: { value: string; label: string | ((view: ViewContext) => string) }[];
      compile?: (value: string, options: OptionValues) => OptionValues;
    }
  | { type: "action"; run: (view: ViewContext) => void }
);

/** While one of these is open the viewer's keys are off. A chord's shape is no modal. */
export const OPEN_OVERLAY = '[role="menu"], [role="dialog"]:not(.chord-popover), dialog[open]';

const PREFIX = "chordc.view.";
/** Values storage would not take: they last for this visit. */
const unsaved = new Map<string, string>();
const listeners = new Set<() => void>();
let revision = 0;

function read(name: string): string | null {
  const kept = unsaved.get(name);
  if (kept !== undefined) return kept;
  try {
    return window.localStorage.getItem(PREFIX + name);
  } catch {
    return null;
  }
}

/** Anything unreadable, or of another type than the default (unless that is null), is the default. */
function parse<T>(raw: string | null, fallback: T): T {
  try {
    const value: unknown = JSON.parse(raw ?? "null");
    const fits = value !== null && typeof value === typeof fallback;
    return fallback === null || fits ? (value as T) : fallback;
  } catch {
    return fallback;
  }
}

export const getViewOption = <T>(name: string, fallback: T): T => parse(read(name), fallback);

export function setViewOption(name: string, value: unknown) {
  const raw = JSON.stringify(value);
  try {
    window.localStorage.setItem(PREFIX + name, raw);
    unsaved.delete(name);
  } catch {
    unsaved.set(name, raw);
  }
  revision++;
  listeners.forEach((changed) => changed());
}

const subscribe = (changed: () => void) => {
  listeners.add(changed);
  return () => void listeners.delete(changed);
};

/** `[value, set]`, shared by everything that names the same option. Give objects a constant default. */
export function useViewOption<T>(name: string, fallback: T) {
  const raw = useSyncExternalStore(subscribe, () => read(name));
  const value = useMemo(() => parse(raw, fallback), [raw, fallback]);
  const set = useCallback((next: T) => setViewOption(name, next), [name]);
  return [value, set] as const;
}

/** Adds what the items' `compile` asks for, in menu order, to the options of the sheet on screen. */
export function applyViewOptions(items: ViewItem[], options: OptionValues) {
  for (const item of items) {
    if (item.type === "toggle") {
      Object.assign(options, item.compile?.(getViewOption(item.id, false), options));
    } else if (item.type === "choice") {
      Object.assign(options, item.compile?.(getViewOption(item.id, item.choices[0].value), options));
    }
  }
  return options;
}

/** Changes whenever any view option does. */
export const useViewRevision = () => useSyncExternalStore(subscribe, () => revision);

/** Runs the item with this key: a toggle flips, a choice moves on. False if there is none. */
export function runViewShortcut(items: ViewItem[], key: string, view: ViewContext) {
  const item = items.find((entry) => entry.shortcut === key);
  if (!item) return false;
  if (item.type === "action") item.run(view);
  else if (item.type === "toggle") setViewOption(item.id, !getViewOption(item.id, false));
  else {
    const values = item.choices.map((choice) => choice.value);
    const next = values.indexOf(getViewOption(item.id, values[0])) + 1;
    setViewOption(item.id, values[next % values.length]);
  }
  return true;
}
