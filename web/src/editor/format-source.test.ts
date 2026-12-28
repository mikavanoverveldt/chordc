import { history, undo } from "@codemirror/commands";
import { EditorState, type Transaction } from "@codemirror/state";
import { expect, it } from "vitest";
import type { TokenLine } from "../api/types";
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
      "C G Am",
      "-  left   centre  right",
      "   indented",
      "~ [C]Hold   on",
      "; literal  spaces",
      "  X B C D",
      "",
    ].join("\n"),
  );
});

it("tidies blank lines like the demo sheets and puts spaces after markers", () => {
  const source = [
    "",
    " ",
    "---",
    "title: X",
    "---",
    "",
    "",
    ":Intro",
    "C   G",
    "",
    "",
    "-lyrics   keep  spaces",
    "Dm7_G7",
    "",
    "# a note   ",
    "Verse:",
    "C G",
    "",
    "+",
    ": Outro",
    "Am F",
    "",
    "",
  ].join("\n");
  expect(formatSource(source)).toBe(
    [
      "---",
      "title: X",
      "---",
      "",
      ": Intro",
      "C G",
      "- lyrics   keep  spaces",
      "Dm7 _ G7",
      "",
      "# a note",
      "Verse:",
      "C G",
      "",
      "+",
      ": Outro",
      "Am F",
      "",
    ].join("\n"),
  );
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
    "---\ntitle: X\n---\n\n<<<\n  keep   spaces  \n\n\ntext   \t\n>>>   \nC G\n",
  );
  expect(formatSource("# <<<  \nC G   \n\n\nAm F\n")).toBe("# <<<\nC G\nAm F\n");
  expect(formatSource("<<<\n  raw   \n\n\n")).toBe("<<<\n  raw   \n\n\n");
});

it("preserves CRLF line endings", () => {
  const source = "---\r\ntitle: X   \r\n---\r\nC G   \r\n\r\n\r\nAm F  \r\n";
  expect(formatSource(source)).toBe("---\r\ntitle: X   \r\n---\r\n\r\nC G\r\nAm F\r\n");
});

it("separates glued chords and indent markers using the token map", () => {
  const tokens: TokenLine[] = [
    {
      line: 1,
      tokens: [
        { start: 0, end: 1, type: "chord" },
        { start: 1, end: 2, type: "chord" },
        { start: 5, end: 7, type: "chord" },
      ],
    },
    {
      line: 2,
      tokens: [
        { start: 2, end: 3, type: "chord" },
        { start: 3, end: 4, type: "chord" },
      ],
    },
  ];
  expect(formatSource("CG   Am\nXXCD", tokens)).toBe("C G Am\nX X C D\n");
});

it("puts spaces around glue, barlines and repeat groups, keeping quotes and colours", () => {
  const source =
    'Dm7_G7   {Em7_A7}  (C   G)x2  C||D  C   "a  note"  D  P1 #f53497 C G # hi   ';
  const expected =
    'Dm7 _ G7 {Em7_A7} ( C G ) x2 C || D C "a  note" D P1 #f53497 C G # hi\n';
  expect(formatSource(source)).toBe(expected);
  expect(formatSource(expected)).toBe(expected);
  expect(formatSource("<Am   <<F  G^ G\n<-   left\n<>   F   Am")).toBe(
    "<Am <<F G^ G\n<-   left\n<> F Am\n",
  );
});

it("formats as one undo step and does nothing to clean text", () => {
  let state = EditorState.create({ doc: "C G\n\n\nAm F   \n", extensions: [history()] });
  const apply = (tr: Transaction) => (state = tr.state);
  apply(state.update({ changes: { from: 0, insert: ": A\n" }, userEvent: "input.type" }));
  const typed = state.doc.toString();
  expect(formatSourceCommand()({ state, dispatch: apply })).toBe(true);
  expect(state.doc.toString()).toBe(": A\nC G\nAm F\n");
  undo({ state, dispatch: apply });
  expect(state.doc.toString()).toBe(typed);

  let calls = 0;
  const clean = EditorState.create({ doc: ": A\nC G\n" });
  expect(formatSourceCommand()({ state: clean, dispatch: () => (calls += 1) })).toBe(false);
  expect(calls).toBe(0);
});
