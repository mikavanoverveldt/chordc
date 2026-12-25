/** Ranks chord completions: chords of the chart, then those of the key, then the rest. */

import type { TokenLine } from "../api/types";
import { parseFrontMatter } from "../lib/frontmatter";
import type { CompletionOption } from "./decorations";

/** `[A]` alone on a line changes the key for the rows below it. */
const KEY_LINE = /^\s*\[\s*([A-H][#b]?(?:m|-)?)\s*\]\s*$/;
const LETTERS = "CDEFGAB";
const NATURALS = [0, 2, 4, 5, 7, 9, 11];
const ACCIDENTALS: Record<string, number> = { "#": 1, b: -1, "♯": 1, "♭": -1 };

/** `[degree, semitones above the tonic, scale step, suffix]`: triads, then sevenths. */
type Degree = [string, number, number, string];
const MAJOR: Degree[] = [
  ["I", 0, 0, ""], ["ii", 2, 1, "m"], ["iii", 4, 2, "m"], ["IV", 5, 3, ""],
  ["V", 7, 4, ""], ["vi", 9, 5, "m"], ["vii°", 11, 6, "dim"],
  ["V7", 7, 4, "7"], ["ii7", 2, 1, "m7"], ["vi7", 9, 5, "m7"], ["iii7", 4, 2, "m7"],
  ["Imaj7", 0, 0, "maj7"], ["IVmaj7", 5, 3, "maj7"], ["viiø7", 11, 6, "m7b5"],
];
// Natural minor, plus the major V that minor songs borrow from harmonic minor.
const MINOR: Degree[] = [
  ["i", 0, 0, "m"], ["ii°", 2, 1, "dim"], ["III", 3, 2, ""], ["iv", 5, 3, "m"],
  ["v", 7, 4, "m"], ["VI", 8, 5, ""], ["VII", 10, 6, ""], ["V", 7, 4, ""],
  ["V7", 7, 4, "7"], ["i7", 0, 0, "m7"], ["iv7", 5, 3, "m7"], ["v7", 7, 4, "m7"],
  ["IIImaj7", 3, 2, "maj7"], ["VImaj7", 8, 5, "maj7"], ["VII7", 10, 6, "7"], ["iiø7", 2, 1, "m7b5"],
];

/** The pitch class of a written note; German `H` is B and German `B` is B flat. */
function pitch(note: string, german: boolean): number {
  const name = german && note === "B" ? "Bb" : note.replace(/^H/, "B");
  const sign = [...name.slice(1)].reduce((sum, char) => sum + (ACCIDENTALS[char] ?? 0), 0);
  return (NATURALS[LETTERS.indexOf(name[0])] + sign + 12) % 12;
}

/** One spelling per chord quality, so `A-`, `Ami` and `Am` count as the same. */
function quality(suffix: string): string {
  return suffix
    .replace(/^(min|mi(?!n)|-)/, "m")
    .replace(/^(j|M|Δ|∆|△)7?(?=$|\d)/, "maj7")
    .replace(/^(°|o)/, "dim")
    .replace(/^ø7?/, "m7b5");
}

/** `pitch:quality` of a chord symbol, without its bass note. */
function identity(chord: string, german: boolean): string {
  const [, root = "", suffix = ""] = /^([A-Ha-h][#b♯♭]?)([^/]*)/.exec(chord) ?? [];
  if (!root) return "";
  let kind = quality(suffix);
  // A lower-case root is minor: `a` is Am, `e7` is Em7.
  if (root[0] !== root[0].toUpperCase() && !/^(m(?!aj)|dim|aug|sus)/.test(kind)) kind = `m${kind}`;
  return `${pitch(root[0].toUpperCase() + root.slice(1), german)}:${kind}`;
}

/** The diatonic chords of a key such as `G`, `F#m` or `Bb major`, correctly spelled. */
export function diatonicChords(key: string, german = false): { name: string; degree: string }[] {
  const match = /^([A-H][#b♯♭]?)\s*(m|-|[Mm]in(?:or)?|[Mm]aj(?:or)?)?$/.exec(key.trim());
  if (!match) return [];
  const [, tonic, mode = ""] = match;
  const tonicPitch = pitch(tonic, german);
  const letter = LETTERS.indexOf(tonic === "H" || (german && tonic === "B") ? "B" : tonic[0]);
  return (/^(m|-|[Mm]in(or)?)$/.test(mode) ? MINOR : MAJOR).map(([degree, interval, step, suffix]) => {
    const at = (letter + step) % 7;
    const off = ((tonicPitch + interval - NATURALS[at] + 18) % 12) - 6;
    let note = LETTERS[at] + (off > 0 ? "#".repeat(off) : "b".repeat(-off));
    if (german) note = note === "B" ? "H" : note === "Bb" ? "B" : note;
    return { name: note + suffix, degree };
  });
}

/** The key in force at the end of `textBefore`: the last key line, else the front matter. */
export function keyAt(source: string, textBefore: string): string {
  const changes = textBefore.split("\n").map((line) => KEY_LINE.exec(line)?.[1]);
  const change = changes.reverse().find(Boolean);
  if (change) return change;
  // As the compiler reads it: comment lines may precede the block, and `Key:` counts.
  const { fields } = parseFrontMatter(source.replace(/^(\s*#.*\n)+/, ""));
  return Object.entries(fields).find(([name]) => name.toLowerCase() === "key")?.[1] ?? "";
}

/** The chords written in the chart, most used first, as the tokenizer saw them. */
export function chartChords(source: string, lines: TokenLine[]): string[] {
  const texts = source.split("\n");
  const counts = new Map<string, number>();
  for (const { line, tokens } of lines) {
    for (const token of tokens) {
      if (token.type !== "chord") continue;
      // Without pushes, strokes, voicing marks and the optional `?`.
      const chord = (texts[line - 1] ?? "")
        .slice(token.start, token.end)
        .replace(/^[<(]+|[?',^.<>]+$/g, "");
      if (/^[A-Ha-h]/.test(chord)) counts.set(chord, (counts.get(chord) ?? 0) + 1);
    }
  }
  return [...counts.keys()].sort((a, b) => counts.get(b)! - counts.get(a)!);
}

/**
 * Boost chart and key chords above the other options, adding the ones the
 * vocabulary lacks.  The gap between the two groups outweighs CodeMirror's
 * preference for shorter labels, and an exactly typed chord still wins.
 */
export function rankChords(
  options: CompletionOption[],
  inChart: string[],
  key: string,
  german = false,
): CompletionOption[] {
  const diatonic = diatonicChords(key, german);
  const degrees = new Map(diatonic.map((chord) => [identity(chord.name, german), chord.degree]));
  const ranked = new Map<string, CompletionOption>();
  inChart.forEach((label, index) => {
    const degree = degrees.get(identity(label, german));
    const detail = degree ? `${degree} · in chart` : "in chart";
    ranked.set(label, { label, type: "constant", detail, boost: Math.max(70, 99 - index) });
  });
  const written = new Set(inChart.map((chord) => identity(chord, german)));
  diatonic.forEach(({ name, degree }, index) => {
    // Already offered under the chart's own spelling.
    if (written.has(identity(name, german))) return;
    ranked.set(name, { label: name, type: "constant", detail: degree, boost: 50 - index });
  });
  return [...ranked.values(), ...options.filter((option) => !ranked.has(option.label))];
}
