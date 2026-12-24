import { fireEvent, render, screen } from "@testing-library/react";
import { EditorPane } from "./EditorPane";
import { StatusBar } from "./StatusBar";

const editor: Record<string, unknown> = {};
vi.mock("../app/store", () => ({ useEditor: () => editor }));
vi.mock("../editor/CodeMirrorEditor", () => ({ CodeMirrorEditor: () => null }));

const tab = { id: "t", path: null, name: "x", source: "C G\nCx G", savedSource: "C G\nCx G" };

it("offers no Discard for a never-saved chart", () => {
  Object.assign(editor, { activeTab: { ...tab, recovered: true } });
  render(<EditorPane />);
  expect(screen.getByRole("button", { name: "Keep" })).toBeDefined();
  expect(screen.queryByRole("button", { name: "Discard" })).toBeNull();
});

it("goes to the problem and says what is wrong", () => {
  const jumpToLine = vi.fn();
  const toast = vi.fn();
  Object.assign(editor, {
    activeTab: tab,
    compile: {
      duration_ms: 1,
      diagnostics: [{ line: 2, column: 1, severity: "warning", message: "unknown chord 'Cx'" }],
    },
    compileStatus: "ok",
    preferences: { autosave: "off" },
    lastDraftAt: {},
    isDirty: () => false,
    singlePane: null,
    jumpToLine,
    toast,
  });
  render(<StatusBar />);
  fireEvent.click(screen.getByRole("button", { name: "0 errors, 1 warning" }));
  expect(jumpToLine).toHaveBeenCalledWith(2, 1, 2);
  expect(toast).toHaveBeenCalledWith("Line 2: unknown chord 'Cx'", "warn");
});
