/** Transpose the selected lines of the source, or the whole chart, as one undo step. */
import { isolateHistory } from "@codemirror/commands";
import { EditorSelection, type EditorState } from "@codemirror/state";
import type { EditorView, KeyBinding } from "@codemirror/view";
import { api } from "../api/client";
import type { OptionValues } from "../api/types";
import { errorMessage, type ShowToast } from "../app/toasts";
import { frontMatterLineCount } from "../lib/frontmatter";

/** Line numbers the selection touches, or null when it means the whole chart. */
export function selectedLines(state: EditorState): number[] | null {
  const { doc } = state;
  const skip = frontMatterLineCount(doc.toString());
  const body = skip && skip < doc.lines ? doc.line(skip + 1).from : 0;
  const lines = new Set<number>();
  for (const { from, to, empty } of state.selection.ranges) {
    if (empty) continue;
    // Select all (with the metadata hidden, that is the body) includes `key:`.
    if (!state.sliceDoc(body, Math.max(body, from)).trim() && !state.sliceDoc(to).trim()) return null;
    // Ending at the start of a line does not take that line.
    const last = doc.lineAt(to - 1).number;
    for (let line = doc.lineAt(from).number; line <= last; line += 1) lines.add(line);
  }
  return lines.size ? [...lines] : null;
}

async function transpose(view: EditorView, semitones: number, toast: ShowToast, options: OptionValues) {
  const { doc } = view.state;
  const lines = selectedLines(view.state);
  const { source } = await api.transpose(doc.toString(), semitones, lines, options);
  // Typed or left meanwhile: never overwrite newer text.
  if (view.state.doc !== doc || !view.dom.isConnected) return;
  const next = source.split("\n");
  const changes = view.state.changes(
    (lines ?? next.map((_, index) => index + 1)).flatMap((number) => {
      const { from, to, text } = doc.line(number);
      return next[number - 1] === text ? [] : [{ from, to, insert: next[number - 1] }];
    }),
  );
  if (changes.empty) {
    toast(lines ? "No chords in the selected lines" : "No chords to transpose");
    return;
  }
  // Keep the selection on the same lines and columns, so it can be moved again.
  const after = changes.apply(doc);
  const keep = (position: number) => {
    const old = doc.lineAt(position);
    const line = after.line(old.number);
    const column = position - old.from;
    return line.from + (column === old.length ? line.length : Math.min(column, line.length));
  };
  const { ranges, mainIndex } = view.state.selection;
  view.dispatch({
    changes,
    selection: EditorSelection.create(
      ranges.map((range) => EditorSelection.range(keep(range.anchor), keep(range.head))),
      mainIndex,
    ),
    annotations: isolateHistory.of("full"),
    userEvent: "input.transpose",
  });
}

let queue: Promise<void> = Promise.resolve();

/** Presses are answered in order, so three quick ones move three semitones. */
export function transposeSelection(
  view: EditorView,
  semitones: number,
  toast: ShowToast,
  options: OptionValues = {},
): Promise<void> {
  queue = queue
    .then(() => transpose(view, semitones, toast, options))
    .catch((error) => void toast("Could not transpose: " + errorMessage(error), "error"));
  return queue;
}

/** Must come before the default keymap, which puts extra cursors on these keys. */
export const transposeKeys = (run: (semitones: number) => void): KeyBinding[] => [
  { key: "Mod-Alt-ArrowUp", run: () => (run(1), true) },
  { key: "Mod-Alt-ArrowDown", run: () => (run(-1), true) },
];
