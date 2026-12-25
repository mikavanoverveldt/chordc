import type { LibraryChart } from "../api/types";
import { songTitle } from "../viewer/SongList";
import { foldText } from "./utils";

export const OPEN_EVENT = "chordc:find-song";

/** Open the song finder from a button, with what was already typed. */
export const openQuickSwitcher = (query = "") =>
  window.dispatchEvent(new CustomEvent(OPEN_EVENT, { detail: query }));

const plain = (text: string) => foldText(text).replace(/♭/g, "b").replace(/♯/g, "#");

/**
 * The songs where every typed word is in the title or artist, or starts the key.
 * Title hits come first; with nothing typed, the last edited songs do.
 */
export function findSongs(charts: LibraryChart[], query: string): LibraryChart[] {
  const words = plain(query).split(/\s+/).filter(Boolean);
  if (!words.length) return [...charts].sort((a, b) => b.edited - a.edited);
  const scored = charts.flatMap((chart) => {
    const title = plain(songTitle(chart));
    const artist = plain(chart.artist);
    const key = plain(chart.key);
    let score = 0;
    for (const word of words) {
      if (title.startsWith(word)) continue;
      if (title.includes(` ${word}`)) score += 1;
      else if (title.includes(word)) score += 2;
      else if (artist.includes(word)) score += 3;
      else if (key.startsWith(word)) score += 4;
      else return [];
    }
    return [{ chart, score }];
  });
  return scored
    .sort((a, b) => a.score - b.score || songTitle(a.chart).localeCompare(songTitle(b.chart)))
    .map((item) => item.chart);
}
