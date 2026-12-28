/**
 * Chords by number: Alt+1..7 types the diatonic chord of the chart's key, and a
 * selection converts between chords and Nashville/Roman degrees. Degrees count
 * from the tonic's major scale, as in `chordc --nns` (in A minor, C is b3).
 */
import { EditorView } from "@codemirror/view";
import type { EditorHandle } from "../editor/types";
import { chartFields, KEY_CHANGE, parseFrontMatter } from "./frontmatter";

export type Conversion = "chords" | "numbers" | "roman";
export type Change = { from: number; to: number; insert: string };
/** `german`: chords are read and written the German way (H is B, B is B flat). */
type Key = { letter: number; pc: number; minor: boolean; german: boolean };

const LETTERS = "CDEFGAB";
const MAJOR = [0, 2, 4, 5, 7, 9, 11];
const MINOR = [0, 2, 3, 5, 7, 8, 10];
const ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII"];
/** Diatonic qualities of a major key; natural minor starts at the sixth. */
const TRIADS = ["", "m", "m", "", "", "m", "dim"];
const SEVENTHS = ["maj7", "m7", "m7", "maj7", "7", "m7", "m7b5"];

const shift = (accidental: string) =>
  [...accidental].reduce((sum, c) => sum + (c === "#" || c === "♯" ? 1 : c === "b" || c === "♭" ? -1 : 0), 0);
const mod = (n: number, m: number) => ((n % m) + m) % m;

const flattened = (german: boolean, letter: string, accidental: string) =>
  german && letter.toUpperCase() === "B" && !accidental ? "b" : accidental;
const letterIndex = (letter: string) => LETTERS.indexOf(letter === "H" ? "B" : letter);

export function parseKey(name: string, german = false): Key | null {
  // Like --nns, anything after the tonic ("G mixolydian") does not hide the key.
  const match = /^([A-Ha-h])([#b♯♭]?)(\s*(?:minor|min|m|-)(?![a-z]))?/.exec(name.trim());
  if (!match) return null;
  const letter = letterIndex(match[1].toUpperCase());
  return {
    letter,
    pc: mod(MAJOR[letter] + shift(flattened(german, match[1], match[2])), 12),
    minor: Boolean(match[3]),
    german,
  };
}

const cMajor = (german: boolean): Key => ({ letter: 0, pc: 0, minor: false, german });

/** The note `semitones` above the tonic, spelled on the letter of `degree` (0-6). */
function note(key: Key, degree: number, semitones: number): string {
  const letter = (key.letter + degree) % 7;
  const off = mod(key.pc + semitones - MAJOR[letter] + 6, 12) - 6;
  const name = LETTERS[letter] + (off < 0 ? "b" : "#").repeat(Math.abs(off));
  return !key.german || letter !== 6 ? name : name === "Bb" ? "B" : `H${name.slice(1)}`;
}

/** The diatonic chord on `degree` (1-7). */
export function diatonicChord(key: Key, degree: number, seventh: boolean): string {
  const index = degree - 1;
  const quality = (seventh ? SEVENTHS : TRIADS)[(index + (key.minor ? 5 : 0)) % 7];
  return note(key, index, (key.minor ? MINOR : MAJOR)[index]) + quality;
}

/** The key in force on each line: front matter, then `[A]` key-change lines. */
function keyNames(lines: string[]): string[] {
  let current = chartFields(lines.join("\n")).key ?? "";
  return lines.map((line) => (current = KEY_CHANGE.exec(line)?.[1] ?? current));
}

const SUFFIX =
  "(?:maj|Maj|min|mi|m|M|j|dim|aug|sus|add|alt|o(?=7|$)|[+°ø△Δ∆-]|/9|[b#♭♯]?(?:13|11|9|7|6|5|4|2)|\\([b#♭♯\\d,]*\\)|\\((?:add|sus|maj)[b#]?\\d*\\))*";
const ACC = "([b#♭♯]{0,2})";
const ROMAN_NOTE = "(VII|VI|V|IV|III|II|I|vii|vi|v|iv|iii|ii|i)";
const DEGREE_RE = new RegExp(`^${ACC}(?:([1-7])|${ROMAN_NOTE})(${SUFFIX})(?:/${ACC}(?:([1-7])|${ROMAN_NOTE}))?(\\??)$`);
const CHORD_RE = new RegExp(`^([A-H])${ACC}(${SUFFIX})(?:/([A-H])${ACC})?(\\??)$`);

const tidy = (suffix: string) => suffix.replace(/^(?:ø7?)/, "m7b5").replace(/^(?:°|o(?=7|$))/, "dim");

function toChord(word: string, key: Key): string | null {
  const m = DEGREE_RE.exec(word);
  if (!m) return null;
  const [, acc, digit, roman, rawSuffix, bassAcc, bassDigit, bassRoman, optional] = m;
  const spell = (accidental: string, number: string | undefined, numeral: string) => {
    const index = number ? Number(number) - 1 : ROMAN.indexOf(numeral.toUpperCase());
    return note(key, index, MAJOR[index] + shift(accidental));
  };
  let suffix = tidy(rawSuffix);
  // A lower-case numeral already says minor.
  if (roman && roman === roman.toLowerCase() && !/^(?:m(?!aj)|-|dim|aug|\+|sus|5)/.test(suffix)) {
    suffix = `m${suffix}`;
  }
  const bass = bassDigit || bassRoman ? `/${spell(bassAcc, bassDigit, bassRoman)}` : "";
  return spell(acc, digit, roman) + suffix + bass + optional;
}

function toDegree(word: string, key: Key, roman: boolean): string | null {
  const m = CHORD_RE.exec(word);
  if (!m) return null;
  const [, letter, acc, suffix, bassLetter, bassAcc, optional] = m;
  const degreeOf = (name: string, accidental: string) => {
    const index = mod(letterIndex(name) - key.letter, 7);
    const semitones = MAJOR[letterIndex(name)] + shift(flattened(key.german, name, accidental)) - key.pc;
    const off = mod(semitones - MAJOR[index] + 6, 12) - 6;
    // "♯", not "#": after a space "#" starts a comment.
    return { acc: (off < 0 ? "b" : "♯").repeat(Math.abs(off)), index };
  };
  const root = degreeOf(letter, acc);
  let body = String(root.index + 1);
  let tail = suffix;
  if (roman) {
    body = ROMAN[root.index];
    const minor = /^(?:min|mi|m(?!aj)|-)/.exec(tail);
    const diminished = /^(?:m7b5|ø7?|dim|°|o(?=7|$))/.exec(tail);
    if (diminished) {
      body = body.toLowerCase();
      const half = /^(?:m7b5|ø)/.test(diminished[0]);
      tail = (half ? "ø7" : "°") + tail.slice(diminished[0].length);
    } else if (minor) {
      body = body.toLowerCase();
      tail = tail.slice(minor[0].length);
    }
  }
  let bass = "";
  if (bassLetter) {
    const low = degreeOf(bassLetter, bassAcc);
    bass = `/${low.acc}${roman ? ROMAN[low.index] : low.index + 1}`;
  }
  return root.acc + body + tail + bass + optional;
}

/** Lines that are not chords: comments, text, titles, floats, definitions, headings. */
const NOT_CHORDS =
  /^(?:[-;:=#/@]|\+(?!\d)|[biur]{1,4}[-=:;]|[<>](?:[biur]{0,4}[-=:]|\s|$)|\[|(?:verse|chorus|bridge|intro|outro)(?:\s*\d+)?\s*:)/i;
/** Words a chord line may carry; any other word means the line is a lyric. */
const CHART_WORDS = /^(?:al|coda|con|rep|senza|to|segno|fine|diamond|fermata|nc|tab|ruler|solid|dashed|dotted)$/i;
const WORD_RE = /(?:[^\s()[\]{}|_"%]|(?<=[^\s(|_])\((?:(?:add|sus|maj)?[b#♭♯]?\d+,?)+\))+/g;

/** Blank out quotes, a trailing comment and repeat counts, keeping positions. */
function mask(line: string): string {
  const blank = (s: string) => " ".repeat(s.length);
  // A `~` line has its chords in brackets; the rest is words.
  if (/^\s*~/.test(line)) return line.replace(/(^|\])[^[]*/g, blank);
  return line
    .replace(/"[^"]*"?/g, blank)
    .replace(/(^|\s)#(?![1-7]).*/g, blank)
    .replace(/%+\d*|\bx\s*\d+|\b\d+\s*x\b/gi, blank);
}

/** The edits that convert every chord or degree lying wholly inside `[from, to]`. */
export function convert(
  source: string,
  from: number,
  to: number,
  target: Conversion,
  german = false,
): { changes: Change[]; noKey: boolean } {
  const lines = source.split("\n");
  const keys = keyNames(lines);
  const skip = parseFrontMatter(source);
  const changes: Change[] = [];
  let noKey = false;
  let offset = 0;
  let block = false;
  for (const [number, line] of lines.entries()) {
    const start = offset;
    offset += line.length + 1;
    const trimmed = line.trim();
    block ||= trimmed.startsWith("<<<");
    const inBlock = block;
    if (trimmed.startsWith(">>>")) block = false;
    if (inBlock || (skip.present && number <= skip.end) || NOT_CHORDS.test(trimmed)) continue;
    if (start > to || start + line.length < from) continue;
    const words = [...mask(line).matchAll(WORD_RE)].map((match) => {
      const lead = /^<*\.*/.exec(match[0])![0].length;
      // "1." is a volta bracket, not the first degree with a diagram dot.
      const core = /^\+?\d+(?:\.-\d+)?\.$/.test(match[0]) ? "" : match[0].slice(lead).replace(/[,^.<>'!]+$/, "");
      return { core, at: start + match.index + lead };
    });
    const lyric = words.some(
      ({ core }) =>
        /^\p{L}[\p{L}'’]+[?:;]?$/u.test(core) &&
        !CHART_WORDS.test(core) &&
        !CHORD_RE.test(core) &&
        !DEGREE_RE.test(core),
    );
    if (lyric) continue;
    const key = parseKey(keys[number], german);
    for (const { core, at } of words) {
      if (at < from || at + core.length > to) continue;
      const insert =
        target === "chords"
          ? toChord(core, key ?? cMajor(german))
          : toDegree(core, key ?? cMajor(german), target === "roman");
      if (insert === null) continue;
      changes.push({ from: at, to: at + core.length, insert });
      noKey ||= !key;
    }
  }
  return { changes, noKey };
}

const CONVERSIONS: [Conversion, string][] = [
  ["chords", "Numbers to chords"],
  ["numbers", "Chords to numbers"],
  ["roman", "Chords to Roman numerals"],
];

export const NO_KEY_MESSAGE = "No key set for this chart, so 1 is C. Set the key in Sheet options.";
/** The parser drops typed degrees, so say so when we write them. */
const NOT_DRAWN_MESSAGE =
  "The sheet cannot draw typed numbers. To show numbers there, keep chords and turn on Nashville numbers in Sheet options.";

/** The conversions the selection offers, each ready to run; for the menus and the palette. */
export function conversionOffers(view: EditorHandle | null, german: boolean, toast: (message: string) => void) {
  const { from, to } = view?.selection() ?? { from: 0, to: 0 };
  if (!view || from === to) return [];
  const source = view.getValue();
  return CONVERSIONS.flatMap(([target, label]) => {
    const { changes, noKey } = convert(source, from, to, target, german);
    const run = () => {
      view.edit(changes);
      if (noKey) toast(NO_KEY_MESSAGE);
      if (target !== "chords") toast(NOT_DRAWN_MESSAGE);
    };
    return changes.length ? [{ label, run }] : [];
  });
}

/** The chord for Alt+`degree` at the caret, spaced from its neighbours. */
export function degreeInsert(
  source: string,
  from: number,
  to: number,
  degree: number,
  seventh: boolean,
  german = false,
): { text: string; noKey: boolean } {
  const before = source.slice(0, from);
  const key = parseKey(keyNames(before.split("\n")).at(-1) || chartFields(source).key || "", german);
  const lead = /[^\s([{|_"<./]$/.test(before) ? " " : "";
  const trail = /^[\s)\]}|_",^/]/.test(source.slice(to)) ? "" : " ";
  return { text: lead + diatonicChord(key ?? cMajor(german), degree, seventh) + trail, noKey: !key };
}

/** A Mac types these chart characters with Option+digit on many layouts. */
const OPTION_TYPES = /^[[\]{}|\\#@~]$/;

/** Alt+1..7 (Shift for sevenths). Reads the physical key, so any keyboard layout works. */
export function degreeKeys(onNoKey: () => void, german: () => boolean) {
  return EditorView.domEventHandlers({
    keydown(event, view) {
      const digit = /^Digit([1-7])$/.exec(event.code);
      // AltGr arrives as Ctrl+Alt and must keep typing its own characters.
      if (!digit || !event.altKey || event.ctrlKey || event.metaKey) return false;
      if (/^Mac/.test(navigator.platform) && OPTION_TYPES.test(event.key)) return false;
      const { from, to } = view.state.selection.main;
      const source = view.state.doc.toString();
      const { text, noKey } = degreeInsert(source, from, to, Number(digit[1]), event.shiftKey, german());
      view.dispatch({
        changes: { from, to, insert: text },
        selection: { anchor: from + text.length },
        scrollIntoView: true,
        userEvent: "input",
      });
      if (noKey) onNoKey();
      event.preventDefault();
      return true;
    },
  });
}
