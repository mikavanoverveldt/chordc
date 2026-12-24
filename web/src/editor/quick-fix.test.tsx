import { fireEvent, render } from "@testing-library/react";
import type { Diagnostic } from "../api/types";
import { CodeMirrorEditor } from "./CodeMirrorEditor";
import type { EditorHandle } from "./types";

const editor: Record<string, unknown> = {};
vi.mock("../app/store", () => ({ useEditor: () => editor }));

const source = "𝄞 RULEER G segnoo\nRULEER";

function typo(line: number, col: number, word: string, replacement: string): Diagnostic {
  return {
    line, column: col, severity: "warning", message: `dropped unknown token '${word}'`,
    fix: { range: { line, col, end_line: line, end_col: col + word.length }, replacement },
  };
}

function mount(compiledSource = source) {
  const editorRef: { current: EditorHandle | null } = { current: null };
  Object.assign(editor, {
    activeTab: { id: compiledSource, source },
    tabs: [],
    tokens: [],
    preferences: { syntaxHighlighting: false, hideFrontMatter: false },
    editorRef,
    setSource: () => {},
    setActiveLine: () => {},
    compiledSource,
    compile: {
      diagnostics: [typo(1, 3, "RULEER", "RULER"), typo(1, 12, "segnoo", "segno"), typo(2, 1, "RULEER", "RULER")],
    },
  });
  const view = render(<CodeMirrorEditor />);
  return { handle: editorRef.current!, content: view.container.querySelector(".cm-content")! };
}

it("Ctrl+. fixes every typo on the caret line only, as one undo step", () => {
  const { handle, content } = mount();
  fireEvent.keyDown(content, { key: ".", code: "Period", keyCode: 190, ctrlKey: true });
  expect(handle.getValue()).toBe("𝄞 RULER G segno\nRULEER");
  handle.undo();
  expect(handle.getValue()).toBe(source);
});

it("leaves a word alone once it has been edited", () => {
  const { handle } = mount();
  handle.replaceRange(3, 9, "Am");
  handle.fixLine(1);
  expect(handle.getValue()).toBe("𝄞 Am G segno\nRULEER");
  // Typed on to the end of the word: it is another word now.
  handle.replaceRange(source.length - 1, source.length - 1, "S");
  handle.fixLine(2);
  expect(handle.getValue()).toBe("𝄞 Am G segno\nRULEERS");
});

it("offers nothing for a compile of other text", () => {
  const { handle } = mount("C\n" + source);
  handle.fixLine(1);
  expect(handle.getValue()).toBe(source);
});
