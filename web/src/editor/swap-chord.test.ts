import { acceptCompletion, autocompletion, currentCompletions } from "@codemirror/autocomplete";
import { EditorState } from "@codemirror/state";
import { EditorView } from "@codemirror/view";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { swapChord, swapCompletions } from "./swap-chord";

const reply = {
  ok: true,
  chord: "G7",
  start: 6,
  end: 8,
  key: "C",
  guessed: true,
  items: [
    { chord: "Db7", reason: "tritone substitute for G7" },
    { chord: "Dm7_G7", reason: "ii–V" },
  ],
};

const views: EditorView[] = [];
function editor(doc: string, at: number) {
  const view = new EditorView({
    state: EditorState.create({
      doc,
      selection: { anchor: at },
      extensions: [autocompletion({ override: [swapCompletions] })],
    }),
    parent: document.body,
  });
  views.push(view);
  return view;
}

afterEach(() => {
  views.splice(0).forEach((view) => view.destroy());
  vi.restoreAllMocks();
});

describe("try another chord", () => {
  it("lists the substitutes in order and replaces just the chord", async () => {
    // The emoji is two UTF-16 units but one of Python's columns.
    const doc = 'C "🎸" G7 C';
    const ask = vi.spyOn(api, "swapChord").mockResolvedValue(reply);
    const view = editor(doc, doc.indexOf("G7") + 1);
    await swapChord(view, {}, vi.fn());
    expect(ask).toHaveBeenCalledWith(doc, 1, 7, {});
    await vi.waitFor(() => expect(currentCompletions(view.state)).toHaveLength(2));
    expect(currentCompletions(view.state).map((item) => item.label)).toEqual(["Db7", "Dm7_G7"]);
    // Enter is ignored for a moment after the list opens.
    await new Promise((resolve) => setTimeout(resolve, 120));
    expect(acceptCompletion(view)).toBe(true);
    expect(view.state.doc.toString()).toBe('C "🎸" Db7 C');
  });

  it("says so when the caret is on no chord", async () => {
    vi.spyOn(api, "swapChord").mockResolvedValue({ ok: true, chord: null, items: [] });
    const toast = vi.fn();
    await swapChord(editor("- words", 3), {}, toast);
    expect(toast).toHaveBeenCalledWith("Put the cursor on a chord first.", "info");
  });

  it("drops an answer that arrives after the text changed", async () => {
    const view = editor("G7", 1);
    vi.spyOn(api, "swapChord").mockImplementation(async () => {
      view.dispatch({ changes: { from: 0, insert: "C " } });
      return { ...reply, start: 0, end: 2 };
    });
    await swapChord(view, {}, vi.fn());
    await new Promise((resolve) => setTimeout(resolve, 120));
    expect(currentCompletions(view.state)).toHaveLength(0);
  });
});
