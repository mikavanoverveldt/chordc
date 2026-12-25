/** Searching the words of a chart: lyric lines, section titles, annotations. */
import type { LibraryChart } from "../api/types";
import { foldText } from "./utils";

/** Shorter than this, a search would find a line in nearly every chart. */
const MIN_LENGTH = 3;
/** How much of a long line stays in front of the match, so the match is in view. */
const LEAD = 16;

/** For comparing words: no case, accents or punctuation, so "dont stop" finds "Don’t stop,". */
function foldWords(text: string): string {
  return foldText(text)
    .replace(/['‘’ʼ`´]/g, "")
    .replace(/[^\p{L}\p{N}#]+/gu, " ");
}

// Charts keep their identity until the library reloads: each is folded once, not per keystroke.
const folded = new WeakMap<LibraryChart, string[]>();

/** The first line with a word starting the query, as `[before, match, after]`; null if none. */
export function lyricMatch(chart: LibraryChart, query: string): [string, string, string] | null {
  const needle = foldWords(query).trim();
  if (needle.length < MIN_LENGTH || !chart.words) return null;
  let lines = folded.get(chart);
  if (!lines) folded.set(chart, (lines = chart.words.map((line) => ` ${foldWords(line)}`)));
  const index = lines.findIndex((line) => line.includes(` ${needle}`));
  return index < 0 ? null : split(chart.words[index], needle);
}

/** Cuts `line` around the folded `needle`, keeping the line's own spelling. */
function split(line: string, needle: string): [string, string, string] {
  // The folded line, remembering where in `line` each of its characters came from.
  let text = " ";
  const from = [0];
  let at = 0;
  for (const char of line) {
    for (const out of foldWords(char)) {
      if (out === " " && text.endsWith(" ")) continue;
      text += out;
      from.push(at);
    }
    at += char.length;
  }
  const found = text.indexOf(` ${needle}`) + 1;
  const start = from[found];
  const last = from[found + needle.length - 1];
  const end = last + String.fromCodePoint(line.codePointAt(last)!).length;
  let before = line.slice(0, start);
  if (before.length > LEAD) before = `…${before.slice(-LEAD).replace(/^\S*\s/, "")}`;
  return [before, line.slice(start, end), line.slice(end)];
}
