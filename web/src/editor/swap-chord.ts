/** "Try another chord": substitutes for the chord at the caret, as a completion list. */
import { startCompletion, type CompletionContext, type CompletionResult } from "@codemirror/autocomplete";
import type { Text } from "@codemirror/state";
import type { EditorView } from "@codemirror/view";
import { api } from "../api/client";
import type { OptionValues } from "../api/types";
import { errorMessage, type ShowToast } from "../app/toasts";

let pending: { doc: Text; pos: number; result: CompletionResult } | null = null;

/** The list that was just asked for; any later completion is the ordinary one. */
export function swapCompletions(context: CompletionContext): CompletionResult | null {
  const ready = pending;
  pending = null;
  return ready && ready.doc === context.state.doc && ready.pos === context.pos ? ready.result : null;
}

export async function swapChord(view: EditorView, options: OptionValues, toast: ShowToast) {
  const { doc, selection } = view.state;
  const pos = selection.main.head;
  const line = doc.lineAt(pos);
  // Python counts code points, the editor UTF-16 units.
  const points = [...line.text];
  const column = [...line.text.slice(0, pos - line.from)].length;
  const offset = (count: number) => line.from + points.slice(0, count).join("").length;
  try {
    const reply = await api.swapChord(doc.toString(), line.number, column, options);
    // Typed or moved on meanwhile: the answer is about another chord.
    if (view.state.doc !== doc || view.state.selection.main.head !== pos) return;
    if (!reply.chord) {
      toast("Put the cursor on a chord first.", "info");
      return;
    }
    const section = `Instead of ${reply.chord} · key of ${reply.key}${reply.guessed ? " (guessed)" : ""}`;
    pending = {
      doc,
      pos,
      result: {
        from: offset(reply.start),
        to: offset(reply.end),
        filter: false,
        options: reply.items.map((item) => ({
          label: item.chord,
          detail: item.reason,
          section,
        })),
      },
    };
    view.focus();
    startCompletion(view);
  } catch (error) {
    toast(errorMessage(error), "error");
  }
}
