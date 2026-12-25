/** "Edit diagram": chord shapes, the names they make and the lines they write. */

import type { TokenLine } from "../api/types";

export type Shape = (number | null)[];


/** `[suffix, intervals, intervals a voicing may leave out]`, common first. */
export type Quality = [string, number[], number[]];

export interface LineEdit {
  /** 1-based; an insert goes before this line. */
  line: number;
  before: string;
  after: string;
  insert: boolean;
}

export interface Voicing {
  label: string;
  frets: string;
  fingering: string | null;
}

export interface VoicingResponse {
  name: string;
  written: string;
  target: string;
  instrument: string;
  /** Open strings as MIDI notes, in the order a shape is written. */
  tuning: number[];
  qualities: Quality[];
  current: { frets: string; fingering: string | null } | null;
  voicings: Voicing[];
  edit: LineEdit;
  dot: LineEdit | null;
  diagramsOff: boolean;
}

export const parseShape = (frets: string): Shape =>
  Array.from(frets.toLowerCase(), (c) => (c === "x" ? null : parseInt(c, 16)));

export const shapeText = (shape: Shape) => shape.map((f) => (f === null ? "x" : f.toString(16))).join("");

/** The token of a `///` line: frets, then fingering when there is one. */
export function shapeToken(shape: Shape, fingering: string): string {
  const frets = shapeText(shape);
  if (fingering) return frets + fingering;
  // Letters alone read as a chord name; an empty fingering says it is a shape.
  return /^[a-f]|^[a-fx]+$/.test(frets) && !frets.startsWith("x") ? frets + "0".repeat(frets.length) : frets;
}

const LETTERS: Record<string, number> = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
const COMMON = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];

/** Which letter, counted from the root's, each semitone above it is written on. */
const DEGREES = [0, 1, 1, 2, 2, 3, 4, 4, 4, 5, 6, 6];
const SIGNS: Record<number, string> = { 11: "b", 0: "", 1: "#" };

/** Note names, spelled for the chord `like` (Gb in Ebm, F# in D). */
export function noteNames(like = ""): string[] {
  const names = [...COMMON];
  const [, tonic, accidental] = /^([A-G])([#b]?)/.exec(like) ?? [];
  if (tonic) {
    const root = LETTERS[tonic] + (accidental === "#" ? 1 : accidental === "b" ? 11 : 0);
    DEGREES.forEach((degree, step) => {
      const letter = "CDEFGAB"[("CDEFGAB".indexOf(tonic) + degree) % 7];
      const pc = (root + step) % 12;
      const sign = SIGNS[(pc - LETTERS[letter] + 12) % 12];
      // Double sharps and flats keep the everyday name.
      if (sign !== undefined) names[pc] = letter + sign;
    });
  }
  for (const [name, letter, sign] of like.matchAll(/(?:^|\/)([A-G])([#b]?)/g)) {
    const note = name.replace("/", "");
    names[(LETTERS[letter] + (sign === "#" ? 1 : sign === "b" ? 11 : 0)) % 12] = note;
  }
  return names;
}

/** Whether the cursor may be on a chord or a `//` line; unknown without highlighting. */
export function mayBeChord(text: string, tokens: TokenLine[], line: number, column: number) {
  if (text.trimStart().startsWith("//")) return true;
  if (!tokens.length) return Boolean(text.trim());
  return Boolean(
    tokens[line - 1]?.tokens.some(
      (token) => token.type === "chord" && token.start <= column && column <= token.end,
    ),
  );
}

/** MIDI notes of the strings that sound. */
export const soundingNotes = (shape: Shape, tuning: number[]) =>
  shape.flatMap((fret, i) => (fret === null ? [] : [tuning[i] + fret]));

/**
 * Chord names for `shape`, best first; `target` leads when the notes make it.
 * A re-entrant tuning (ukulele) has no dependable bass, so no slash names.
 */
export function chordNames(shape: Shape, tuning: number[], qualities: Quality[], target = ""): string[] {
  const notes = soundingNotes(shape, tuning);
  if (!notes.length) return [];
  const names = noteNames(target);
  const bass = Math.min(...notes) % 12;
  const reentrant = tuning[0] > tuning[1];
  const all = new Set(notes.map((n) => n % 12));
  const find = (pcs: Set<number>, over: number | null) => {
    const found: { name: string; rank: number }[] = [];
    for (const root of pcs) {
      qualities.forEach(([suffix, intervals, optional], index) => {
        const tones = intervals.map((step) => (root + step) % 12);
        const fits =
          [...pcs].every((pc) => tones.includes(pc)) &&
          intervals.every((step, i) => pcs.has(tones[i]) || optional.includes(step));
        if (!fits) return;
        const under = over ?? (reentrant || bass === root ? null : bass);
        found.push({
          name: names[root] + suffix + (under === null ? "" : `/${names[under]}`),
          rank: (under === null ? 0 : 10000) + (tones.length - pcs.size) * 100 + index,
        });
      });
    }
    return found.sort((a, b) => a.rank - b.rank).map((item) => item.name);
  };
  let found = find(all, null);
  // A bass note outside the chord, as in C/Bb.
  if (!found.length && !reentrant) found = find(new Set([...all].filter((pc) => pc !== bass)), bass);
  // A ukulele plays C/E as C.
  const wanted = reentrant ? target.replace(/\/[A-G][#b]?$/, "") : target;
  return found.includes(wanted) ? [wanted, ...found.filter((name) => name !== wanted)] : found;
}

/** `source` with each edit's line written around its `text`. */
export function applyEdits(source: string, edits: { edit: LineEdit; text: string }[]): string {
  const lines = source.split("\n");
  // Bottom up, replacements first, so an inserted line shifts nothing still to do.
  const ordered = [...edits].sort(
    (a, b) => b.edit.line - a.edit.line || Number(a.edit.insert) - Number(b.edit.insert),
  );
  for (const { edit, text } of ordered) {
    const written = (edit.before + text + edit.after).split("\n");
    lines.splice(edit.line - 1, edit.insert ? 0 : 1, ...written);
  }
  return lines.join("\n");
}
