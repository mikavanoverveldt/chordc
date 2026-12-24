import { EditorSelection, EditorState } from "@codemirror/state";
import { EditorView } from "@codemirror/view";
import { afterEach, describe, expect, it } from "vitest";
import { multiCursor, selectAllOccurrences, selectNextOccurrence } from "./multiCursor";

const CHART = "---\nkey: G\n---\n\n: Verse\nG Gm G#m G_C D/G\n: Chorus\nF#m G\n";

let view: EditorView;
afterEach(() => view.destroy());

function open(at: number, doc = CHART) {
  view = new EditorView({
    state: EditorState.create({ doc, selection: { anchor: at }, extensions: multiCursor }),
  });
  return view;
}
const lines = () =>
  view.state.selection.ranges.map((range) => [view.state.doc.lineAt(range.from).number, range.from - view.state.doc.lineAt(range.from).from]);
const texts = () => view.state.selection.ranges.map((range) => view.state.sliceDoc(range.from, range.to));

describe("multiple cursors", () => {
  it("renames one chord everywhere, leaving Gm, G#m and the key alone", () => {
    open(CHART.indexOf("G Gm"));
    selectAllOccurrences(view);
    expect(lines()).toEqual([[6, 0], [6, 9], [6, 15], [8, 4]]);
    view.dispatch(view.state.replaceSelection("A"));
    expect(view.state.doc.toString()).toBe("---\nkey: G\n---\n\n: Verse\nA Gm G#m A_C D/A\n: Chorus\nF#m A\n");
  });

  it("leaves augmented, minus-minor chords and D.C. / N.C. alone", () => {
    open(0, "C G+ C- D.C. al Fine\nN.C. D G^ C\n");
    selectAllOccurrences(view);
    expect(lines()).toEqual([[1, 0], [2, 10]]);
    view.dispatch({ selection: { anchor: view.state.doc.toString().indexOf("D G^") } });
    selectAllOccurrences(view);
    expect(lines()).toEqual([[2, 5]]);
  });

  it("takes a sharp chord as one word", () => {
    open(CHART.indexOf("G#m") + 1);
    selectNextOccurrence(view);
    expect(texts()).toEqual(["G#m"]);
  });

  it("adds the next occurrence, wrapping round, and stops when all are taken", () => {
    open(CHART.lastIndexOf("G"));
    for (let press = 0; press < 7; press += 1) selectNextOccurrence(view);
    expect(lines()).toEqual([[6, 0], [6, 9], [6, 15], [8, 4]]);
    expect(view.state.selection.main.from).toBe(CHART.lastIndexOf("G"));
  });

  it("matches inside words when the selection is part of one", () => {
    open(0);
    const from = CHART.indexOf("Gm") + 1;
    view.dispatch({ selection: EditorSelection.single(from, from + 1) });
    selectAllOccurrences(view);
    expect(texts()).toEqual(["m", "m", "m"]);
  });
});
