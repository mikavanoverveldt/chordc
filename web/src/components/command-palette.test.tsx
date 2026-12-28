import { act, fireEvent, render, screen } from "@testing-library/react";
import { CommandPalette } from "./CommandPalette";

const editor: Record<string, unknown> = {};
vi.mock("../app/store", () => ({ useEditor: () => editor }));

const setup = () => {
  const spies = { save: vi.fn(), insertText: vi.fn(), setSinglePane: vi.fn() };
  const tab = { id: "t", name: "x", source: "C G" };
  Object.assign(editor, {
    ...spies,
    activeTab: tab,
    tabs: [tab],
    preferences: { syntaxHighlighting: true, hideFrontMatter: false, autoCompile: true },
    compileStatus: "ok",
    singlePane: "preview",
    editorRef: { current: null },
    setOptionsOpen: vi.fn(),
  });
  render(<CommandPalette />);
  return spies;
};

const type = (text: string) =>
  fireEvent.change(screen.getByRole("combobox"), { target: { value: text } });
const press = (key: string) => fireEvent.keyDown(screen.getByRole("combobox"), { key });
const run = () => {
  press("Enter");
  act(() => void vi.runAllTimers());
};

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

it("opens with Ctrl+Shift+P, filters, and Enter runs the command once it has closed", () => {
  const { save } = setup();
  expect(screen.queryByRole("dialog")).toBeNull();
  // false: the browser's own print shortcut was stopped.
  expect(fireEvent.keyDown(window, { key: "P", ctrlKey: true, shiftKey: true })).toBe(false);
  expect(screen.getByRole("option", { name: /^Save Ctrl\+S/ })).toBeDefined();
  type("save");
  expect(screen.getAllByRole("option")[0].textContent).toBe("SaveCtrl+S");
  run();
  expect(save).toHaveBeenCalledOnce();
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("finds an insert by several words and by arrow key, and brings the editor forward", () => {
  const { insertText, setSinglePane } = setup();
  fireEvent.keyDown(window, { key: "F1" });
  type("insert simile");
  press("ArrowDown");
  press("Enter");
  act(() => void vi.advanceTimersByTime(0));
  // Behind the preview there is no editor yet: the pane comes first, then the insert.
  expect(setSinglePane).toHaveBeenCalledWith("editor");
  expect(insertText).not.toHaveBeenCalled();
  act(() => void vi.runAllTimers());
  expect(insertText).toHaveBeenCalledWith("%% ");
});

it("offers formatting the source", () => {
  setup();
  const formatSource = vi.fn();
  editor.editorRef = {
    current: { formatSource, hasSelectedLines: () => false, selection: () => ({ from: 0, to: 0 }) },
  };
  editor.singlePane = null;
  fireEvent.keyDown(window, { key: "F1" });
  type("format source");
  expect(screen.getAllByRole("option")[0].textContent).toBe("Format source");
  run();
  expect(formatSource).toHaveBeenCalledOnce();
});

it("offers copying as text and finding a song", () => {
  setup();
  const opened = vi.fn();
  window.addEventListener("chordc:find-song", opened, { once: true });
  fireEvent.keyDown(window, { key: "F1" });
  type("copy as text");
  expect(screen.getAllByRole("option")[0].textContent).toBe("Copy as text");
  type("find a song");
  run();
  expect(opened).toHaveBeenCalledOnce();
});

it("does nothing on Enter when nothing matches, and F1 closes it again", () => {
  const { insertText, save } = setup();
  fireEvent.keyDown(window, { key: "F1" });
  type("zzzz");
  run();
  expect(screen.getByRole("status").textContent).toBe("No matching command");
  fireEvent.keyDown(window, { key: "F1" });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(save).not.toHaveBeenCalled();
  expect(insertText).not.toHaveBeenCalled();
});
