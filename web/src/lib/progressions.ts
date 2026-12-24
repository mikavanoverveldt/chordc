/** Common progressions, written out in the key in effect where they are inserted. */

import { frontMatterLineCount, parseFrontMatter } from "./frontmatter";

/** [letters above the tonic, semitones above the tonic, chord suffix] */
type Degree = [number, number, string];

const I: Degree = [0, 0, ""];
const ii: Degree = [1, 2, "m"];
const iii: Degree = [2, 4, "m"];
const IV: Degree = [3, 5, ""];
const V: Degree = [4, 7, ""];
const vi: Degree = [5, 9, "m"];
const vii: Degree = [6, 11, "dim"];
// Minor keys
const i: Degree = [0, 0, "m"];
const iiDim: Degree = [1, 2, "dim"];
const bIII: Degree = [2, 3, ""];
const iv: Degree = [3, 5, "m"];
const bVI: Degree = [5, 8, ""];
const bVII: Degree = [6, 10, ""];

const as = ([step, semitones]: Degree, suffix: string): Degree => [step, semitones, suffix];

type Shape = { numerals: string; chords: Degree[] };

export type Progression = { id: string; name: string; major?: Shape; minor?: Shape };

/** A missing shape means: write the other one from the relative key. */
export const PROGRESSIONS: Progression[] = [
  { id: "axis", name: "Axis", major: { numerals: "I V vi IV", chords: [I, V, vi, IV] } },
  { id: "fifties", name: "50s", major: { numerals: "I vi IV V", chords: [I, vi, IV, V] } },
  {
    id: "two-five-one",
    name: "ii-V-I",
    major: { numerals: "ii7 V7 Imaj7", chords: [as(ii, "m7"), as(V, "7"), as(I, "maj7"), as(I, "maj7")] },
    minor: { numerals: "iiø7 V7 i", chords: [as(ii, "m7b5"), as(V, "7"), i, i] },
  },
  { id: "andalusian", name: "Andalusian", minor: { numerals: "i ♭VII ♭VI V", chords: [i, bVII, bVI, V] } },
  {
    id: "circle",
    name: "Circle of fifths",
    major: { numerals: "I IV vii° iii vi ii V I", chords: [I, IV, vii, iii, vi, ii, V, I] },
    minor: { numerals: "i iv ♭VII ♭III ♭VI ii° V i", chords: [i, iv, bVII, bIII, bVI, iiDim, V, i] },
  },
  {
    id: "royal-road",
    name: "Royal Road",
    major: { numerals: "IVmaj7 V7 iii7 vi", chords: [as(IV, "maj7"), as(V, "7"), as(iii, "m7"), vi] },
  },
  {
    id: "blues-8",
    name: "8-bar blues",
    major: {
      numerals: "I7 V7 IV7 IV7 I7 V7 I7 V7",
      chords: [I, V, IV, IV, I, V, I, V].map((degree) => as(degree, "7")),
    },
    minor: {
      numerals: "i7 V7 iv7 iv7 i7 V7 i7 V7",
      chords: [as(i, "m7"), as(V, "7"), as(iv, "m7"), as(iv, "m7"), as(i, "m7"), as(V, "7"), as(i, "m7"), as(V, "7")],
    },
  },
];

const LETTERS = "CDEFGAB";
const NATURALS = [0, 2, 4, 5, 7, 9, 11];
const PLAIN = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];

export type Key = { letter: number; pc: number; minor: boolean };

export const KEY_CHOICES = [
  ...PLAIN,
  ...["C", "C#", "D", "Eb", "E", "F", "F#", "G", "G#", "A", "Bb", "B"].map((name) => `${name}m`),
];

/** `Bb`, `F#m`, `A minor`; with German note reading `H` is B and `B` is B flat. */
export function parseKey(name: string, german = false): Key | null {
  const match = /^([A-Ha-h])([#♯b♭]?)\s*(.*)$/.exec(name.trim());
  if (!match) return null;
  let [, note, accidental] = match;
  note = note.toUpperCase();
  if (note === "H") note = "B";
  else if (note === "B" && german && !accidental) accidental = "b";
  const letter = LETTERS.indexOf(note);
  const shift = accidental ? (/[#♯]/.test(accidental) ? 1 : -1) : 0;
  const minor = /^(-|m(?!aj|ix)|dor|phr|aeo)/i.test(match[3]);
  return { letter, pc: (NATURALS[letter] + shift + 12) % 12, minor };
}

function transpose(key: Key, step: number, semitones: number) {
  return { letter: (key.letter + step) % 7, pc: (key.pc + semitones) % 12 };
}

function noteName({ letter, pc }: { letter: number; pc: number }, german: boolean): string {
  const shift = ((pc - NATURALS[letter] + 18) % 12) - 6;
  // Double sharps and flats are correct on paper and useless on stage.
  const name = Math.abs(shift) > 1 ? PLAIN[pc] : LETTERS[letter] + ["b", "", "#"][shift + 1];
  if (!german) return name;
  return name === "B" ? "H" : name === "Bb" ? "B" : name;
}

export function writeProgression(progression: Progression, key: Key, german = false) {
  let shape = key.minor ? progression.minor : progression.major;
  let tonic = key;
  let relative: string | null = null;
  if (!shape) {
    shape = (key.minor ? progression.major : progression.minor)!;
    tonic = { ...transpose(key, ...((key.minor ? [2, 3] : [5, 9]) as [number, number])), minor: !key.minor };
    relative = noteName(tonic, german) + (tonic.minor ? "m" : "");
  }
  const chords = shape.chords.map(
    ([step, semitones, suffix]) => noteName(transpose(tonic, step, semitones), german) + suffix,
  );
  const lines: string[] = [];
  for (let at = 0; at < chords.length; at += 4) lines.push(chords.slice(at, at + 4).join(" "));
  return { numerals: shape.numerals, text: lines.join("\n"), relative };
}

/** The last `[G]` key change above `line`, or else the front matter key. */
export function keyAt(source: string, line: number): string {
  const lines = source.split("\n");
  const front = frontMatterLineCount(source);
  const upTo = line <= front ? lines.length : line;
  for (let index = upTo - 1; index >= front; index -= 1) {
    const change = /^\s*\[\s*([A-H][#b]?(?:m|-)?)\s*\]\s*$/.exec(lines[index]);
    if (change) return change[1];
  }
  return parseFrontMatter(source).fields.key ?? "";
}

/**
 * Where `block` goes so it gets lines of its own: in place of a blank cursor
 * line, else below it and the text lines under it. A cursor in the front matter means the end of the chart.
 */
export function placeBlock(source: string, line: number, block: string) {
  const lines = source.split("\n");
  const at = line <= frontMatterLineCount(source) ? lines.length - 1 : line - 1;
  const blank = !lines[at].trim();
  // Lyrics belong to the chord line above them: go below, not between.
  let last = at;
  while (!blank && /^\s*(?:[biur]*[-;]|[~&])/.test(lines[last + 1] ?? "")) last += 1;
  const end = lines.slice(0, last + 1).join("\n").length;
  const start = end - lines[last].length;
  if (blank) {
    return { start, end, text: at === lines.length - 1 ? `${block}\n` : block };
  }
  return { start: end, end, text: `\n${block}` };
}
