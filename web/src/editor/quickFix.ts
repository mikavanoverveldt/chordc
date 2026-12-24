/** One-click typo fixes: the "did you mean" replacements the compiler offers. */
import type { DecorationSet, EditorView } from "@codemirror/view";
import type { Diagnostic } from "../api/types";

export type QuickFix = { from: number; to: number; was: string; replacement: string };

/** Where a fix lands in `doc`. The compiler counts characters, the editor UTF-16 units. */
export function quickFix(diagnostic: Diagnostic, doc: EditorView["state"]["doc"]): QuickFix | null {
  const { fix } = diagnostic;
  if (!fix || fix.range.line < 1 || fix.range.line > doc.lines) return null;
  const line = doc.line(fix.range.line);
  const chars = Array.from(line.text);
  const from = line.from + chars.slice(0, fix.range.col - 1).join("").length;
  const to = line.from + chars.slice(0, fix.range.end_col - 1).join("").length;
  return { from, to, was: doc.sliceString(from, to), replacement: fix.replacement };
}

/**
 * Apply every fix on the line holding `pos` (or only the one starting at `only`)
 * as one undo step. Text edited since the compile is left alone.
 */
export function applyFixes(view: EditorView, marks: DecorationSet, pos: number, only?: number): boolean {
  const line = view.state.doc.lineAt(pos);
  const changes: { from: number; to: number; insert: string }[] = [];
  marks.between(line.from, line.to, (from, to, value) => {
    const fix = value.spec.fix as QuickFix | undefined;
    if (!fix || (only !== undefined && from !== only)) return;
    // The mark does not grow with typing at its edges, so look there too.
    const around = view.state.sliceDoc(Math.max(0, from - 1), from) + view.state.sliceDoc(to, to + 1);
    if (view.state.sliceDoc(from, to) === fix.was && !/[A-Za-z0-9]/.test(around)) {
      changes.push({ from, to, insert: fix.replacement });
    }
  });
  if (!changes.length) return false;
  view.dispatch({ changes, userEvent: "input.fix" });
  return true;
}
