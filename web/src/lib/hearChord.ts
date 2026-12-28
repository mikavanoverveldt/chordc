/** Alt+click or Alt+Enter on a chord in the source strums it, at the pitch the band hears. */
import { EditorView, keymap } from "@codemirror/view";
import { api } from "../api/client";
import type { OptionValues, TokenLine } from "../api/types";
import { audioContext, chordNotes, playChord, stopAll } from "./audio";
import { parseFrontMatter } from "./frontmatter";

/** The chord symbol at (or ending at) a 0-based column: a chord, or a `[D]` marker in text. */
export function chordAt(lines: TokenLine[], line: number, text: string, column: number): string | null {
  const tokens = lines.find((item) => item.line === line)?.tokens ?? [];
  const chords = tokens.filter((token) => token.type === "chord");
  const chord =
    chords.find((token) => column >= token.start && column < token.end) ??
    chords.find((token) => column === token.end);
  if (chord) return text.slice(chord.start, chord.end);
  if (tokens.some((token) => token.type === "comment" && column >= token.start)) return null;
  for (const marker of text.matchAll(/\[([^\][]+)\]/g)) {
    if (column >= marker.index && column <= marker.index + marker[0].length) return marker[1];
  }
  return null;
}

const pitchClass = (note: string) => {
  const root = /^[A-Ha-h][#b♯♭]*/.exec(note);
  const bass = root ? chordNotes(root[0])[0] : undefined;
  return bass === undefined ? null : bass % 12;
};

/**
 * The notes that sound for a written chord: transposed like the sheet, and raised by the
 * capo unless the written chords already are the sounding ones ("capo shapes").
 */
export function soundingNotes(symbol: string, source: string, options: OptionValues): number[] {
  const fields: Record<string, string> = {};
  // The compiler also allows comment lines above the front matter.
  const chart = source.replace(/^(?:[ \t]*(?:#.*)?\r?\n)+/, "");
  for (const [name, value] of Object.entries(parseFrontMatter(chart).fields)) {
    fields[name.toLowerCase()] = value;
  }
  const german = options.note_reading === "german";
  // German reading: a bare B (or b) is B flat.
  const read = (name: string) => (german ? name.replace(/(^\(?|\/)([Bb])(?![#b♯♭])/g, "$1$2b") : name);
  let shift = Number(options.transpose) || 0;
  const note = (name: unknown) => pitchClass(read(String(name ?? "").trim()));
  const to = note(options.key);
  const from = note(options.source_key || fields.key);
  if (to !== null && from !== null) shift += to - from;
  if (!options.capo_shapes && /^\d+$/.test(fields.capo ?? "")) shift += Number(fields.capo);
  // The shortest way there, so the chord stays in the middle of the keyboard.
  const step = ((((shift + 5) % 12) + 12) % 12) - 5;
  return chordNotes(read(symbol)).map((midi) => midi + step);
}

/** Strums the chord at a document position, if there is one. */
export async function hearChord(view: EditorView, position: number, options: OptionValues) {
  const source = view.state.doc.toString();
  const line = view.state.doc.lineAt(position);
  // Still inside the key press or click: browsers only let sound start from one.
  if (!audioContext()) return;
  let lines: TokenLine[];
  try {
    lines = (await api.tokens(source)).lines;
  } catch {
    return;
  }
  const symbol = chordAt(lines, line.number, line.text, position - line.from);
  const notes = symbol ? soundingNotes(symbol, source, options) : [];
  if (!notes.length) return;
  stopAll();
  playChord(notes);
}

/** Alt+Enter at the cursor, Alt+click on a chord. Alt+drag still selects a rectangle. */
export function hearChordExtension(options: () => OptionValues) {
  return [
    keymap.of([
      {
        key: "Alt-Enter",
        run: (view) => {
          void hearChord(view, view.state.selection.main.head, options());
          return true;
        },
      },
    ]),
    EditorView.domEventHandlers({
      click(event, view) {
        if (!event.altKey || !view.state.selection.main.empty) return false;
        const position = view.posAtCoords({ x: event.clientX, y: event.clientY });
        if (position === null) return false;
        // Past the end of a line the nearest position is its last chord, which was not clicked.
        const at = view.coordsAtPos(position);
        if (at && Math.abs(event.clientX - at.left) <= view.defaultCharacterWidth) {
          void hearChord(view, position, options());
        }
        return false;
      },
    }),
  ];
}
