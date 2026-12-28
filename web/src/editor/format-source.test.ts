import { history, undo } from "@codemirror/commands";
import { EditorState, type Transaction } from "@codemirror/state";
import { expect, it } from "vitest";
import { formatSource, formatSourceCommand } from "./formatSource";

it("trims trailing whitespace without changing indentation or chart text", () => {
  const source = [
    "  # note   ",
    ": Verse   ",
    "C   G  Am   ",
    "-  left   centre  right \t",
    "   indented   ",
    "~ [C]Hold   on   ",
    "; literal  spaces ",
    "  X B C D\t",
    "",
  ].join("\n");
  expect(formatSource(source)).toBe(
    [
      "  # note",
      ": Verse",
      "C   G  Am",
      "-  left   centre  right",
      "   indented",
      "~ [C]Hold   on",
      "; literal  spaces",
      "  X B C D",
      "",
    ].join("\n"),
  );
});

it("removes leading, trailing and repeated blank lines, and ensures one final newline", () => {
  expect(formatSource("\n \n\t\n: A   \nC G\n  \n\t\n\nAm F\n   \n\t\n")).toBe(
    ": A\nC G\n\nAm F\n",
  );
  expect(formatSource("C G")).toBe("C G\n");
  expect(formatSource("C G\n")).toBe("C G\n");
  expect(formatSource("")).toBe("");
  expect(formatSource(" \n\t\n")).toBe("");
});

it("keeps front matter byte for byte and tidies only its surrounding body", () => {
  const source =
    "---  \ntitle: My Song   \nartist:\n\nkey: C  \n---   \n\n\n\n: Verse   \nC G  \n";
  expect(formatSource(source)).toBe(
    "---  \ntitle: My Song   \nartist:\n\nkey: C  \n---   \n\n: Verse\nC G\n",
  );
});

it("keeps free-text blocks verbatim, even unclosed ones", () => {
  const source =
    "---\ntitle: X\n---\n<<<\n  keep   spaces  \n\n\ntext   \t\n>>>   \n\n\nC G   \n";
  expect(formatSource(source)).toBe(
    "---\ntitle: X\n---\n<<<\n  keep   spaces  \n\n\ntext   \t\n>>>   \n\nC G\n",
  );
  expect(formatSource("# <<<  \nC G   \n\n\nAm F\n")).toBe("# <<<\nC G\n\nAm F\n");
  expect(formatSource("<<<\n  raw   \n\n\n")).toBe("<<<\n  raw   \n\n\n");
});

it("preserves CRLF line endings", () => {
  const source = "---\r\ntitle: X   \r\n---\r\nC G   \r\n\r\n\r\nAm F  \r\n";
  expect(formatSource(source)).toBe("---\r\ntitle: X   \r\n---\r\nC G\r\n\r\nAm F\r\n");
});

it("formats as one undo step and does nothing to clean text", () => {
  let state = EditorState.create({ doc: "C G\n\n\nAm F   \n", extensions: [history()] });
  const apply = (tr: Transaction) => (state = tr.state);
  apply(state.update({ changes: { from: 0, insert: ": A\n" }, userEvent: "input.type" }));
  const typed = state.doc.toString();
  expect(formatSourceCommand({ state, dispatch: apply })).toBe(true);
  expect(state.doc.toString()).toBe(": A\nC G\n\nAm F\n");
  undo({ state, dispatch: apply });
  expect(state.doc.toString()).toBe(typed);

  let calls = 0;
  const clean = EditorState.create({ doc: ": A\nC G\n" });
  expect(formatSourceCommand({ state: clean, dispatch: () => (calls += 1) })).toBe(false);
  expect(calls).toBe(0);
});
