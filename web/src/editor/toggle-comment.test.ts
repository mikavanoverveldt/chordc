import { history, undo } from "@codemirror/commands";
import { EditorSelection, EditorState, type Transaction } from "@codemirror/state";
import { expect, it } from "vitest";
import { commentToggle, toggleComment } from "./toggleComment";

/** `|` marks the caret; two of them a selection. */
function start(marked: string): EditorState {
  const [before, ...rest] = marked.split("|");
  const head = rest.length > 1 ? before.length + rest[0].length : before.length;
  return EditorState.create({
    doc: before + rest.join(""),
    selection: EditorSelection.single(before.length, head),
    extensions: [history(), commentToggle],
  });
}

function toggle(state: EditorState): EditorState {
  let next = state;
  toggleComment({ state, dispatch: (tr: Transaction) => (next = tr.state) });
  return next;
}

const text = (state: EditorState) => state.doc.toString();

it("toggles the caret line and every selected line", () => {
  const one = toggle(start(": V\nC |G\nAm"));
  expect(text(one)).toBe(": V\n# C G\nAm");
  expect(text(toggle(one))).toBe(": V\nC G\nAm");

  // A selection, even over a title, is just those lines; a note keeps its own `#`.
  const many = toggle(start("|: V\n# softly\nF# G|\nAm"));
  expect(text(many)).toBe("# : V\n# # softly\n# F# G\nAm");
  expect(text(toggle(many))).toBe(": V\n# softly\nF# G\nAm");
});

it("mutes a whole section and brings it back exactly", () => {
  const source = [
    ": Ver|se",
    "# play softly",
    "<- 5",
    "C G",
    "",
    "Am F",
    "> band in",
    "",
    "= Chorus",
    "F G",
  ].join("\n");
  const muted = toggle(start(source));
  expect(text(muted)).toBe(
    "# : Verse\n# # play softly\n# <- 5\n# C G\n\n# Am F\n> band in\n\n= Chorus\nF G",
  );
  expect(text(toggle(muted))).toBe(source.replace("|", ""));
});

it("stops at any kind of title, muted or not, and at a page break", () => {
  for (const next of ["= B", "b: B", "[Chorus]", "Bridge:", "<= B", "+ B", "+", "# : B"]) {
    expect(text(toggle(start(`: |A\nC\n${next}\nD`))), next).toBe(`# : A\n# C\n${next}\nD`);
  }
  // Unmuting does not reach into the next muted section.
  expect(text(toggle(start("# : |A\n# C\n# : B\n# D")))).toBe(": A\nC\n# : B\n# D");
  // The last section runs to the end.
  expect(text(toggle(start("|[Outro]\nC\n> fade")))).toBe("# [Outro]\n# C\n# > fade");
});

it("takes the labels above its title along, and leaves chart-wide diagrams", () => {
  const source = "C\n> band in\n\n= |Chorus\nF G\n///def F 133211";
  const muted = toggle(start(source));
  expect(text(muted)).toBe("C\n# > band in\n\n# = Chorus\n# F G\n///def F 133211");
  expect(text(toggle(muted))).toBe(source.replace("|", ""));
  // Unmuting the section before a muted one keeps that one's label muted.
  expect(text(toggle(start("# : |A\n# C\n# > in\n# : B\n# D")))).toBe(": A\nC\n# > in\n# : B\n# D");
});

it("does not take a line inside a free text block for a title", () => {
  const source = "|: A\n<<<\n= not a title\n>>>\nC\n: B";
  const muted = toggle(start(source));
  expect(text(muted)).toBe("# : A\n# <<<\n# = not a title\n# >>>\n# C\n: B");
  expect(text(toggle(muted))).toBe(source.replace("|", ""));
  // A lone commented-out opener opens nothing.
  expect(text(toggle(start("|: A\n# <<<\n: B")))).toBe("# : A\n# # <<<\n: B");
});

it("is one undo step, also right after typing", () => {
  let state = start(": A|\nC\nD");
  const apply = (tr: Transaction) => (state = tr.state);
  apply(state.update({ changes: { from: 3, insert: "x" }, userEvent: "input.type" }));
  state = toggle(state);
  expect(text(state)).toBe("# : Ax\n# C\n# D");
  undo({ state, dispatch: apply });
  expect(text(state)).toBe(": Ax\nC\nD");
});

it("leaves a reprint under the muted section", () => {
  expect(text(toggle(start(": A|\nC\n@Chorus\n~ [G]la")))).toBe("# : A\n# C\n@Chorus\n~ [G]la");
});
