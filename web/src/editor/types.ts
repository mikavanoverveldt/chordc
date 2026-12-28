import type { Command } from "@codemirror/view";

export interface EditorHandle {
  insert(text: string): void;
  selection(): { from: number; to: number };
  /** Several edits as one undo step, leaving them selected. */
  edit(changes: { from: number; to: number; insert: string }[]): void;
  replaceAll(text: string): void;
  /** `length` selects that many characters from the column. */
  jumpToLine(line: number, column?: number, length?: number): void;
  placeCursorAt(clientX: number, clientY: number): void;
  foldAll(): void;
  unfoldAll(): void;
  replaceRange(start: number, end: number, text: string): void;
  focus(): void;
  blur(): void;
  undo(): void;
  redo(): void;
  openSearch(): void;
  renameChord(): void;
  /** The selected lines, else the whole chart, by semitones. */
  transpose(semitones: number): void;
  /** False when `transpose` would move the whole chart. */
  hasSelectedLines(): boolean;
  toggleComment(): void;
  formatSource(): void;
  /** Strums the chord at the cursor, if it is on one. */
  hearChord(): void;
  run(command: Command): void;
  getValue(): string;
  getCursorLine(): number;
}
