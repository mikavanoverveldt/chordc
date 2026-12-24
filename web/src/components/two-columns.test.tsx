import { fireEvent, render, screen, within } from "@testing-library/react";
import { SheetOptions } from "./SheetOptions";

const editor: Record<string, unknown> = {};
vi.mock("../app/store", () => ({ useEditor: () => editor }));

it("shows the chart's columns and sends the choice as a number", () => {
  const setOption = vi.fn();
  // jsdom has no modal dialogs
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
  Object.assign(editor, {
    activeTab: { id: "t", path: null, name: "x", source: "---\ncolumns: 2\n---\nC G" },
    options: {},
    effective: { options: { columns: { value: 2, source: "front_matter" } } },
    setOption,
  });
  render(<SheetOptions open onClose={() => {}} />);
  fireEvent.click(screen.getByRole("tab", { name: /Page/ }));
  const group = screen.getByRole("radiogroup", { name: "Columns" });
  expect(within(group).getByRole<HTMLInputElement>("radio", { name: "2" }).checked).toBe(true);
  fireEvent.click(within(group).getByRole("radio", { name: "1" }));
  expect(setOption).toHaveBeenCalledWith("columns", 1);
});
