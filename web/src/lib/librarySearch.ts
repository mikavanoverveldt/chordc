/** The library search: plain words, plus `key:G`-style operators that must all hold. */
import type { LibraryChart } from "../api/types";
import { foldText } from "./utils";

type Test = (chart: LibraryChart, value: string) => boolean;

/** "B♭ minor" and "bbm" are one key; "G" and "Gm" are two. */
const keyName = (key: string) =>
  foldText(key)
    .replace(/♭/g, "b")
    .replace(/♯/g, "#")
    .replace(/\s+/g, "")
    .replace(/min(or)?$|-$/, "m")
    .replace(/maj(or)?$/, "");

/** `3`, `90-120`, `90-` or `-120`. */
function inRange(number: number, range: string): boolean {
  const match = /^(\d*)([-–]?)(\d*)$/.exec(range);
  if (!match) return false;
  const [, low, dash, high] = match;
  if (!dash) return number === Number(low);
  return (low || high) !== "" &&
    number >= Math.min(Number(low || 0), Number(high || Infinity)) &&
    number <= (high ? Math.max(Number(low || 0), Number(high)) : Infinity);
}

const OPERATORS: Record<string, Test> = {
  key: (chart, value) => keyName(chart.key) === keyName(value),
  artist: (chart, value) => foldText(chart.artist).includes(foldText(value)),
  capo: (chart, value) => inRange(chart.capo ?? 0, value),
  // The tempo is free text ("♩ = 96"): its first number of two or three digits counts.
  tempo: (chart, value) => inRange(Number(/\d{2,3}/.exec(chart.tempo ?? "")?.[0] ?? NaN), value),
  folder: (chart, value) => foldText(chart.folder).includes(foldText(value)),
  has: (chart, value) => foldText(value) === "lyrics" && chart.lyrics,
};

export function parseSearch(query: string) {
  // Phone keyboards type curly quotes.
  const text = query
    .replace(/[“”„]/g, '"')
    // "key:E minor" is one key, not the key E and the word "minor".
    .replace(/(key:[a-g][#b♯♭]?) (?=(?:minor|major)(?!\S))/gi, "$1")
    .trim();
  const terms: { test: Test; value: string }[] = [];
  const rest = text.replace(
    /(?<!\S)([a-z]+):(?:\s*"([^"]*)"?|\s*(?![a-z]+:)([^\s"]+))?/gi,
    (whole, name: string, quoted: string | undefined, bare: string | undefined) => {
      const test = OPERATORS[name.toLowerCase()];
      if (!test) return whole; // "Re: Stacks" is a title
      const value = (quoted ?? bare ?? "").trim();
      // Still being typed: no filter yet.
      if (value) terms.push({ test, value });
      return " ";
    },
  );
  const operators = rest !== text;
  const words = operators ? rest.replace(/"/g, "").replace(/\s+/g, " ").trim() : query.trim();
  return { operators, words: foldText(words), terms };
}

export function searchMatcher(query: string): (chart: LibraryChart) => boolean {
  const { words, terms } = parseSearch(query);
  return (chart) =>
    terms.every((term) => term.test(chart, term.value)) &&
    (!words ||
      foldText(`${chart.title} ${chart.artist} ${chart.key} ${chart.path}`).includes(words));
}
