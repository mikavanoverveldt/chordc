import { history, undo } from "@codemirror/commands";
import { codeFolding, foldEffect, foldedRanges } from "@codemirror/language";
import { EditorState } from "@codemirror/state";
import { EditorView } from "@codemirror/view";
import { editSection, sectionCommand } from "./moveSection";
import { foldAt } from "./folds";

const run = (source: string, caret: number, step: -1 | 0 | 1) =>
  editSection(source.split("\n"), caret, step)?.lines.join("\n") ?? null;

const song = "---\ntitle: T\n---\n: Intro\nC\n\n# quietly\n: Verse  soft\nD E\n\n= Chorus\nF G\n";

it("swaps with the neighbour; comments travel, blank lines and metadata stay", () => {
  const up = "---\ntitle: T\n---\n# quietly\n: Verse  soft\nD E\n\n: Intro\nC\n\n= Chorus\nF G\n";
  expect(run(song, 8, -1)).toBe(up);
  expect(run(up, 4, 1)).toBe(song);
  expect(run(song, 10, 1)).toBeNull(); // the last section
  expect(run(song, 3, -1)).toBeNull(); // the first one
  expect(run(song, 1, 1)).toBeNull(); // metadata
});

it("keeps a page break in place and knows pasted and floating titles", () => {
  expect(run("[Verse]\nC\n+ Chorus\nF", 2, -1)).toBe("= Chorus\nF\n+\n[Verse]\nC");
  expect(run("<= A\nC\n+\nBridge:\nG", 0, 1)).toBe("Bridge:\nG\n+\n<= A\nC");
  // A float above the chords and a `:` inside a free-text block start nothing.
  expect(run(": A\n< 5\nC\n<<<\n: not a title\n>>>\n: B\nG", 6, -1)).toBe(": B\nG\n: A\n< 5\nC\n<<<\n: not a title\n>>>");
  expect(run("C G\nAm F", 0, 0)).toBeNull();
});

it("numbers the copy with the next free number", () => {
  expect(run(": Verse\nC\n\n: Chorus\nF", 0, 0)).toBe(": Verse\nC\n\n: Verse 2\nC\n\n: Chorus\nF");
  expect(run("= Verse  [D] soft\nC\n: verse 2\nD", 0, 0)).toBe("= Verse  [D] soft\nC\n= Verse 3  [D] soft\nC\n: verse 2\nD");
  expect(run("[Chorus]\nC", 0, 0)).toBe("[Chorus]\nC\n\n[Chorus 2]\nC");
  expect(run("Verse 1:\nC\n", 1, 0)).toBe("Verse 1:\nC\n\nVerse 2:\nC\n");
  expect(run(": Outro x2\nC", 0, 0)).toBe(": Outro x2\nC\n\n: Outro 2 x2\nC");
});

it("is one undo step, moves the caret along and keeps folds", () => {
  const doc = ": A\nC\n: B\nD";
  const view = new EditorView({
    state: EditorState.create({
      doc,
      selection: { anchor: doc.indexOf("B") },
      extensions: [history(), codeFolding()],
    }),
  });
  view.dispatch({ effects: foldEffect.of(foldAt(doc, 0)!) });
  sectionCommand(-1)(view);
  expect(view.state.doc.toString()).toBe(": B\nD\n: A\nC");
  expect(view.state.selection.main.head).toBe(2);
  const folded: string[] = [];
  for (const it = foldedRanges(view.state).iter(); it.value; it.next()) {
    folded.push(view.state.doc.lineAt(it.from).text);
  }
  expect(folded).toEqual([": A"]);
  undo(view);
  expect(view.state.doc.toString()).toBe(doc);
  view.destroy();
});
