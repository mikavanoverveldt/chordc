export interface EditorHandle {
  insert(text: string): void;
  replaceAll(text: string): void;
  /** `length` selects that many characters from the column. */
  jumpToLine(line: number, column?: number, length?: number): void;
  placeCursorAt(clientX: number, clientY: number): void;
  /** Apply the "did you mean" fixes on that line. */
  fixLine(line: number): void;
  foldAll(): void;
  unfoldAll(): void;
  replaceRange(start: number, end: number, text: string): void;
  focus(): void;
  blur(): void;
  undo(): void;
  redo(): void;
  openSearch(): void;
  getValue(): string;
  getCursorLine(): number;
}
