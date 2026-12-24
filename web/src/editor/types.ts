export interface EditorHandle {
  insert(text: string): void;
  replaceAll(text: string): void;
  /** `length` selects that many characters from the column. */
  jumpToLine(line: number, column?: number, length?: number): void;
  placeCursorAt(clientX: number, clientY: number): void;
  /** Move the caret's section up (-1) or down (1), or duplicate it (0). */
  section(step: -1 | 0 | 1): void;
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
