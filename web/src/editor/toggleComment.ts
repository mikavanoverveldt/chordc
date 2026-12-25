/** Ctrl+/ comments lines out with `#`; on a section title it mutes the whole section. */
import { isolateHistory, toggleLineComment } from "@codemirror/commands";
import {
  EditorState,
  type ChangeSpec,
  type Extension,
  type StateCommand,
  type TransactionSpec,
} from "@codemirror/state";
import { keymap } from "@codemirror/view";
import { isSectionLine } from "./folds";

/** `:` `=` `<=` `>=`, `+ Title` and `@Name` start a section; pasted headings come from isSectionLine. */
const TITLE = /^\s*(?:(?:[<>][biur]*=|[biur]*[:=])(?![:=])|\+(?!\s*\d)\s*\S|@\s*\S)/;
const PAGE_BREAK = /^\s*\+\s*$/;
const COMMENT = /^(\s*)# ?/;
/** Other `<`/`>` labels print on the row after them. */
const FLOAT = /^\s*[<>](?:[biur]{0,4}[-:]|\s|$)/;
/** `///` diagram definitions print nothing and serve the whole chart. */
const SILENT_DEF = /^\s*(?:\/{3}|\/{5})(?!\/)/;

/** Which lines start a section or a page, muted ones included. */
function sectionStarts(lines: string[]): ("title" | "break" | null)[] {
  // Nothing inside `<<<` … `>>>` is a title; a muted block ends with its comments.
  let block: "live" | "muted" | null = null;
  return lines.map((line) => {
    const bare = line.replace(COMMENT, "$1");
    const muted = bare !== line;
    if (block === "muted" && !muted && line.trim()) block = null;
    if (block) {
      if ((block === "muted" ? bare : line).trim().startsWith(">>>")) block = null;
      return null;
    }
    if (bare.trim().startsWith("<<<")) block = muted ? "muted" : "live";
    if (PAGE_BREAK.test(bare)) return "break";
    return TITLE.test(bare) || isSectionLine(bare.trim()) ? "title" : null;
  });
}

/** With just a caret on a section title: mute or unmute everything under it. */
function sectionChanges(state: EditorState) {
  const { ranges, main } = state.selection;
  if (ranges.length > 1 || !main.empty) return null;
  const lines = state.doc.toString().split("\n");
  const first = state.doc.lineAt(main.head).number - 1;
  const starts = sectionStarts(lines);
  if (starts[first] !== "title") return null;
  let end = first + 1;
  while (end < lines.length && !starts[end]) end += 1;
  const mute = !COMMENT.test(lines[first]);
  // A label just above a title belongs to its section: take the ones above this
  // title along, and leave the ones above the next.
  let begin = first;
  while (begin > 0) {
    const above = lines[begin - 1];
    const own = mute ? above : above.replace(COMMENT, "$1");
    if (above.trim() && !FLOAT.test(own) && !(mute && COMMENT.test(above))) break;
    begin -= 1;
  }
  let lastRow = end - 1;
  if (end < lines.length) {
    while (/^\s*(?:#|$)/.test(lines[lastRow]) || FLOAT.test(lines[lastRow])) lastRow -= 1;
  }
  // Unmuting before a still muted title leaves that title's labels muted.
  let stop = end;
  if (!mute && end < lines.length && COMMENT.test(lines[end])) {
    while (!lines[stop - 1].trim() || FLOAT.test(lines[stop - 1].replace(COMMENT, "$1"))) stop -= 1;
  }
  return lines.slice(begin, stop).flatMap((text, offset): ChangeSpec[] => {
    const index = begin + offset;
    const { from } = state.doc.line(index + 1);
    if (mute) {
      const skip =
        !text.trim() ||
        SILENT_DEF.test(text) ||
        (index < first && !FLOAT.test(text)) ||
        (index > lastRow && FLOAT.test(text));
      return skip ? [] : [{ from, insert: "# " }];
    }
    const found = COMMENT.exec(text);
    return found ? [{ from: from + found[1].length, to: from + found[0].length }] : [];
  });
}

export const toggleComment: StateCommand = ({ state, dispatch }) => {
  // Always one undo step of its own, however soon after typing.
  const send = (spec: TransactionSpec) =>
    dispatch(state.update(spec, { annotations: isolateHistory.of("full"), scrollIntoView: true }));
  const changes = sectionChanges(state);
  if (changes) {
    send({ changes, selection: state.selection.map(state.changes(changes), 1) });
  } else {
    toggleLineComment({
      state,
      dispatch: ({ changes, selection }) => send({ changes, selection }),
    });
  }
  return true;
};

export const commentToggle: Extension = [
  EditorState.languageData.of(() => [{ commentTokens: { line: "#" } }]),
  keymap.of([{ key: "Mod-/", run: toggleComment }]),
];
