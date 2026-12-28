import { fireEvent, render, screen } from "@testing-library/react";
import { KeyRow } from "./KeyRow";

const insertText = vi.fn();
const undo = vi.fn();
const formatSource = vi.fn();
vi.mock("../app/store", () => ({
  useEditor: () => ({ insertText, editorRef: { current: { undo, formatSource } } }),
}));

it("inserts chart characters and undoes without taking focus", () => {
  render(<KeyRow onInsertMenu={() => {}} />);
  fireEvent.click(screen.getByRole("button", { name: "Two spaces: next column" }));
  expect(insertText).toHaveBeenCalledWith("  ");
  fireEvent.click(screen.getByRole("button", { name: "Undo" }));
  expect(undo).toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Format source" }));
  expect(formatSource).toHaveBeenCalledOnce();
  // A cancelled mousedown keeps focus, and so the keyboard, in the editor.
  expect(fireEvent.mouseDown(screen.getByRole("button", { name: "Undo" }))).toBe(false);
});
