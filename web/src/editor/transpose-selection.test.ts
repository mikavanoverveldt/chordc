import { history, undo } from "@codemirror/commands";
import { EditorState } from "@codemirror/state";
import { EditorView } from "@codemirror/view";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { selectedLines, transposeSelection } from "./transposeSelection";

const SOURCE = "---\nkey: C\n---\nC F\nG C\n";
const UP = "---\nkey: Db\n---\nDb Gb\nAb Db\n";

const state = (anchor: number, head = anchor) =>
  EditorState.create({ doc: SOURCE, selection: { anchor, head }, extensions: [history()] });
const open: EditorView[] = [];
const view = (anchor: number, head = anchor) => {
  const made = new EditorView({ state: state(anchor, head), parent: document.body });
  open.push(made);
  return made;
};
const at = (text: string) => SOURCE.indexOf(text);

afterEach(() => {
  vi.restoreAllMocks();
  // Before jsdom gets to measure text, which it cannot.
  open.splice(0).forEach((made) => made.destroy());
});

describe("selectedLines", () => {
  it("means the whole chart without a selection, or with all of the body selected", () => {
    expect(selectedLines(state(at("G C")))).toBeNull();
    expect(selectedLines(state(at("C F"), SOURCE.length))).toBeNull();
  });

  it("takes whole lines, not the one the selection only reaches the start of", () => {
    expect(selectedLines(state(at("F"), at("G C")))).toEqual([4]);
    expect(selectedLines(state(at("F"), at("G C") + 1))).toEqual([4, 5]);
  });
});

describe("transposeSelection", () => {
  it("rewrites only the selected lines, keeps them selected, and undoes in one step", async () => {
    const send = vi.spyOn(api, "transpose").mockResolvedValue({ source: UP });
    const editor = view(at("C F"), at("C F") + 3);
    await transposeSelection(editor, 1, vi.fn());
    expect(send).toHaveBeenCalledWith(SOURCE, 1, [4], {});
    expect(editor.state.doc.toString()).toBe(SOURCE.replace("C F", "Db Gb"));
    const { from, to } = editor.state.selection.main;
    expect(editor.state.sliceDoc(from, to)).toBe("Db Gb");
    undo(editor);
    expect(editor.state.doc.toString()).toBe(SOURCE);
  });

  it("drops an answer that arrives after more typing", async () => {
    const editor = view(0);
    vi.spyOn(api, "transpose").mockImplementation(async () => {
      editor.dispatch({ changes: { from: SOURCE.length, insert: "Am" } });
      return { source: UP };
    });
    await transposeSelection(editor, 1, vi.fn());
    expect(editor.state.doc.toString()).toBe(SOURCE + "Am");
  });

  it("says why when it fails", async () => {
    vi.spyOn(api, "transpose").mockRejectedValue(new Error("offline"));
    const toast = vi.fn();
    await transposeSelection(view(0), 1, toast);
    expect(toast).toHaveBeenCalledWith("Could not transpose: offline", "error");
  });
});
