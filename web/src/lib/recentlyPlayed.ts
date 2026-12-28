/** When each chart was last played, and how often. Kept on this device, per library folder. */
import { useEffect, useRef } from "react";

export type Played = Record<string, { at: number; count: number }>;

/** A sheet on screen this long was played, not just looked up. */
export const PLAYED_AFTER_MS = 30_000;

const storageKey = (folder: string) => `chordc.played:${folder}`;

export function readPlayed(folder: string | undefined): Played {
  if (!folder) return {};
  try {
    return JSON.parse(localStorage.getItem(storageKey(folder)) || "{}") ?? {};
  } catch {
    return {};
  }
}

function writePlayed(folder: string, played: Played) {
  try {
    localStorage.setItem(storageKey(folder), JSON.stringify(played));
  } catch {
    /* quota/private mode: this play is not remembered */
  }
}

/** The history follows charts and folders that are renamed or moved in the app. */
export function movePlayed(folder: string | undefined, mapped: (path: string) => string) {
  if (!folder) return;
  const entries = Object.entries(readPlayed(folder));
  if (entries.every(([path]) => mapped(path) === path)) return;
  // Moved entries last: they win over history left by a deleted chart that had the new name.
  entries.sort(([a], [b]) => Number(mapped(a) !== a) - Number(mapped(b) !== b));
  writePlayed(folder, Object.fromEntries(entries.map(([path, value]) => [mapped(path), value])));
}

/** Counts `path` once after 30 seconds with its sheet on screen; time in the background is left out. */
export function usePlayTimer(folder: string | undefined, path: string, shown: boolean) {
  const counted = useRef("");
  useEffect(() => {
    if (!folder || !shown || counted.current === path) return;
    let left = PLAYED_AFTER_MS;
    let since = 0;
    let timer = 0;
    const count = () => {
      counted.current = path;
      const played = readPlayed(folder);
      played[path] = { at: Date.now(), count: (played[path]?.count ?? 0) + 1 };
      writePlayed(folder, played);
    };
    const run = () => {
      window.clearTimeout(timer);
      if (since) left -= Date.now() - since;
      since = 0;
      if (document.visibilityState === "hidden" || counted.current === path) return;
      since = Date.now();
      timer = window.setTimeout(count, left);
    };
    run();
    document.addEventListener("visibilitychange", run);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", run);
    };
  }, [folder, path, shown]);
  // Another song in between makes coming back a new play.
  useEffect(
    () => () => {
      counted.current = "";
    },
    [path],
  );
}

/** "Today", "3 weeks ago", by calendar day. */
export function playedAgo(at: number, now = Date.now()): string {
  const day = (time: number) => new Date(time).setHours(0, 0, 0, 0);
  const days = Math.round((day(now) - day(at)) / 86_400_000);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  const ago = (count: number, unit: string) => `${count} ${unit}${count === 1 ? "" : "s"} ago`;
  if (days < 7) return ago(days, "day");
  if (days < 60) return ago(Math.floor(days / 7), "week");
  if (days < 365) return ago(Math.floor(days / 30.4), "month");
  return ago(Math.floor(days / 365), "year");
}
