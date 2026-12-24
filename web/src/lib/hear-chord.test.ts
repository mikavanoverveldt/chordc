import type { TokenLine } from "../api/types";
import { chordNotes } from "./audio";
import { chordAt, soundingNotes } from "./hearChord";

const chart = (capo: number) => `---\nkey: C\ncapo: ${capo}\n---\nAm7/G C\n`;
const classes = (notes: number[]) => [...new Set(notes.map((note) => note % 12))].sort();

it("finds the chord under or just before the cursor, and [D] markers in lyrics", () => {
  const lines: TokenLine[] = [
    { line: 1, tokens: [{ start: 0, end: 2, type: "chord" }, { start: 2, end: 3, type: "chord" }] },
    { line: 2, tokens: [{ start: 0, end: 9, type: "text" }] },
  ];
  expect(chordAt(lines, 1, "AmG", 2)).toBe("G");
  expect(chordAt(lines, 1, "AmG", 3)).toBe("G");
  expect(chordAt(lines, 2, "- a [D] b", 5)).toBe("D");
  expect(chordAt(lines, 2, "- a [D] b", 2)).toBeNull();
});

it("sounds written shapes at the capo, keeping the slash bass lowest", () => {
  // Am7/G with capo 2 is heard as Bm7/A.
  expect(soundingNotes("Am7/G", chart(2), {})).toEqual(chordNotes("Bm7/A"));
  expect(soundingNotes("Am7/G", chart(2), { capo_shapes: true })).toEqual(chordNotes("Am7/G"));
  expect(soundingNotes("Am7/G", `# rehearsal copy\n${chart(2)}`, {})).toEqual(chordNotes("Bm7/A"));
});

it("follows the sheet's transposition without wandering up the keyboard", () => {
  expect(soundingNotes("C", chart(0), { transpose: 14 })).toEqual(chordNotes("D"));
  expect(soundingNotes("C", chart(0), { key: "A" })).toEqual(chordNotes("C").map((n) => n - 3));
  expect(classes(soundingNotes("G", chart(3), { key: "D" }))).toEqual(classes(chordNotes("C")));
});

it("reads B as B flat in German charts", () => {
  expect(soundingNotes("B", "", { note_reading: "german" })).toEqual(chordNotes("Bb"));
  expect(soundingNotes("G/B", "", { note_reading: "german" })).toEqual(chordNotes("G/Bb"));
  expect(soundingNotes("bm", "", { note_reading: "german" })).toEqual(chordNotes("bbm"));
});
