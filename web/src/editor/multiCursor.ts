/**
 * Multiple cursors: Ctrl+D (next occurrence), Ctrl+Shift+L (all), Alt+click
 * (add or remove a cursor). Alt+drag stays a column selection.
 */
import { foldedRanges, unfoldEffect } from "@codemirror/language";
import { SearchCursor } from "@codemirror/search";
import { EditorSelection, EditorState, type SelectionRange, type StateEffect } from "@codemirror/state";
import { EditorView, keymap, rectangularSelection } from "@codemirror/view";
import { frontMatterLineCount } from "../lib/frontmatter";

/**
 * A chord name is one word, so "G" is not found in "G#m", "G-", "G+" or "G°",
 * and "_" (split bar) or "/" separates two. "D.C.", "D.S." and "N.C." are one
 * word too: renaming D or C must not break them.
 */
const WORD = /[dn]\.[cs]\.?|[\p{L}\p{N}#♯♭][\p{L}\p{N}#♯♭+°△-]*/giu;

function wordAt(state: EditorState, pos: number): SelectionRange | null {
  const line = state.doc.lineAt(pos);
  for (const match of line.text.matchAll(WORD)) {
    const from = line.from + match.index;
    const to = from + match[0].length;
    if (from <= pos && pos <= to) return EditorSelection.range(from, to);
  }
  return null;
}

/**
 * Every place the text of `range` occurs. A whole word only finds whole words,
 * so "G" leaves "Gm" alone; a selection in the chart body never reaches into the
 * metadata block (renaming a chord must not rename the key or the title).
 */
function occurrences(state: EditorState, range: SelectionRange): SelectionRange[] {
  const skip = frontMatterLineCount(state.doc.toString());
  const body = skip && skip < state.doc.lines ? state.doc.line(skip + 1).from : 0;
  const text = state.sliceDoc(range.from, range.to);
  const whole = (from: number, to: number) => {
    const word = wordAt(state, from);
    return word?.from === from && word.to === to;
  };
  const wholeOnly = whole(range.from, range.to);
  const found: SelectionRange[] = [];
  const cursor = new SearchCursor(state.doc, text, range.from >= body ? body : 0);
  while (!cursor.next().done) {
    const { from, to } = cursor.value;
    if (!wholeOnly || whole(from, to)) found.push(EditorSelection.range(from, to));
  }
  return found;
}

/** Selects, and opens any folded section that now holds a selection. */
function select(view: EditorView, selection: EditorSelection, reveal: SelectionRange) {
  const effects: StateEffect<unknown>[] = [EditorView.scrollIntoView(reveal.to)];
  for (const range of selection.ranges) {
    foldedRanges(view.state).between(range.from, range.to, (from, to) => {
      if (from < range.to && range.from < to) effects.push(unfoldEffect.of({ from, to }));
    });
  }
  view.dispatch({ selection, effects, userEvent: "select.search" });
}

export function selectNextOccurrence(view: EditorView): boolean {
  const { state } = view;
  const { ranges, main, mainIndex } = state.selection;
  if (ranges.some((range) => range.empty)) {
    const words = ranges.map((range) => (range.empty && wordAt(state, range.head)) || range);
    select(view, EditorSelection.create(words, mainIndex), words[mainIndex]);
    return true;
  }
  const text = state.sliceDoc(main.from, main.to);
  if (ranges.some((range) => state.sliceDoc(range.from, range.to) !== text)) return false;
  const free = occurrences(state, main).filter((found) =>
    ranges.every((range) => found.to <= range.from || found.from >= range.to),
  );
  const next = free.find((found) => found.from >= ranges[ranges.length - 1].to) ?? free[0];
  if (next) select(view, state.selection.addRange(next, false), next);
  return true;
}

export function selectAllOccurrences(view: EditorView): boolean {
  const { main } = view.state.selection;
  const range = main.empty ? wordAt(view.state, main.head) : main;
  if (!range) return false;
  const found = occurrences(view.state, range);
  const index = found.findIndex((item) => item.from <= range.from && range.from < item.to);
  if (index < 0) return false;
  select(view, EditorSelection.create(found, index), found[index]);
  return true;
}

/**
 * The column selection, except that only a click (not a drag) keeps the cursors
 * already there: Alt+click adds one, or removes the one clicked.
 */
const columnStyle = EditorState.create({ extensions: rectangularSelection() })
  .facet(EditorView.mouseSelectionStyle)[0];

const altMouse = EditorView.mouseSelectionStyle.of((view, event) => {
  const style = columnStyle(view, event);
  if (!style) return null;
  const at = (e: MouseEvent) => view.posAtCoords({ x: e.clientX, y: e.clientY }, false);
  const start = at(event);
  const before = view.state.selection;
  return {
    update: style.update,
    get(current, extend, multiple) {
      const click = at(current) === start;
      if (click && multiple && before.ranges.length > 1) {
        const rest = before.ranges.filter((range) => start < range.from || start > range.to);
        if (rest.length && rest.length < before.ranges.length) {
          return EditorSelection.create(rest, Math.max(0, rest.indexOf(before.main)));
        }
      }
      return style.get(current, extend, multiple && click);
    },
  };
});

export const multiCursor = [
  EditorState.allowMultipleSelections.of(true),
  // Ctrl/Cmd+click is CodeMirror's own way; keep it beside Alt+click.
  EditorView.clickAddsSelectionRange.of((event) => event.altKey || event.ctrlKey || event.metaKey),
  altMouse,
  // Double-click takes the whole of "F#m".
  EditorState.languageData.of(() => [{ wordChars: "#♯♭" }]),
  keymap.of([
    { key: "Mod-d", run: selectNextOccurrence, preventDefault: true },
    { key: "Mod-Shift-l", run: selectAllOccurrences, preventDefault: true },
  ]),
];
