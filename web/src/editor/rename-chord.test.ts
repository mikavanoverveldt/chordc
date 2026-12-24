import { EditorState } from "@codemirror/state";
import { EditorView } from "@codemirror/view";
import { history, undo } from "@codemirror/commands";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import type { TokenLine } from "../api/types";
import { chordRename, chordSpots, openChordRename, renameScope } from "./renameChord";

/** Chord tokens as the server sends them: every `G…` word outside `- ` lines. */
function fakeLines(source: string): TokenLine[] {
  return source.split("\n").map((text, index) => ({
    line: index + 1,
    tokens: text.startsWith("- ")
      ? []
      : [...text.matchAll(/[A-G][^\s_]*/g)].map((match) => {
          const start = Array.from(text.slice(0, match.index)).length;
          return { start, end: start + match[0].length, type: "chord" };
        }),
  }));
}

const SOURCE = "G G7 G?_C\n- G is home\nC G";

// jsdom has no layout; CodeMirror measures the field's position.
Range.prototype.getClientRects = () => [] as unknown as DOMRectList;

afterEach(() => {
  vi.restoreAllMocks();
  document.body.innerHTML = "";
});

describe("chord spots", () => {
  it("keeps the optional mark out of the name and counts emoji as the editor does", () => {
    const source = "\u{1F3B8} G?";
    const [spot] = chordSpots(source, fakeLines(source));
    expect(spot.name).toBe("G");
    expect(source.slice(spot.from, spot.to)).toBe("G");
  });

  it("takes a selected chord everywhere and a wider selection only inside", () => {
    const spots = chordSpots(SOURCE, fakeLines(SOURCE));
    expect(renameScope(spots, 0, 1, 1)).toMatchObject({ initial: "G", selection: false, spots });
    const wide = renameScope(spots, 0, 9, 9);
    expect(wide.selection).toBe(true);
    expect(wide.spots.map((spot) => spot.name)).toEqual(["G", "G7", "G", "C"]);
    expect(renameScope(spots, 12, 12, 12).initial).toBeUndefined();
  });
});

describe("the F2 field", () => {
  async function open(anchor: number, head = anchor) {
    vi.spyOn(api, "tokens").mockImplementation(async (source) => ({ lines: fakeLines(source) }));
    const view = new EditorView({
      parent: document.body,
      state: EditorState.create({ doc: SOURCE, selection: { anchor, head }, extensions: [history(), chordRename] }),
    });
    openChordRename(view);
    await vi.waitFor(() => expect(document.querySelector(".cm-rename-chord")).not.toBeNull());
    return view;
  }
  function submit(value: string) {
    document.querySelector<HTMLInputElement>(".cm-rename-chord input")!.value = value;
    document.querySelector<HTMLFormElement>(".cm-rename-chord")!.requestSubmit();
  }

  it("renames exactly that chord as one undo step", async () => {
    const view = await open(0);
    submit("A");
    await vi.waitFor(() => expect(view.state.doc.toString()).toBe("A G7 A?_C\n- G is home\nC A"));
    expect(document.querySelector(".cm-rename-chord")).toBeNull();
    undo(view);
    expect(view.state.doc.toString()).toBe(SOURCE);
  });

  it("stays inside the selection and refuses what is not a chord", async () => {
    const view = await open(0, 9);
    submit("hello there");
    await vi.waitFor(() => expect(document.body.textContent).toContain("is not a chord"));
    expect(view.state.doc.toString()).toBe(SOURCE);
    submit("D");
    await vi.waitFor(() => expect(view.state.doc.toString()).toBe("D G7 D?_C\n- G is home\nC G"));
  });
});
