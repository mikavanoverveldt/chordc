export interface EditorHandle {
  insert(text: string): void;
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
  /** Strums the chord at the cursor, if it is on one. */
  hearChord(): void;
  getValue(): string;
  getCursorLine(): number;
}
