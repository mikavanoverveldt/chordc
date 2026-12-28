import { fireEvent, render, screen } from "@testing-library/react";
import { mergeCompileOptions } from "../app/compile";
import { SheetOptions } from "./SheetOptions";

const editor: Record<string, unknown> = {};
vi.mock("../app/store", () => ({ useEditor: () => editor }));

beforeAll(() => {
  HTMLDialogElement.prototype.showModal ??= function showModal(this: HTMLDialogElement) { this.open = true; };
});

function open(source: string, compileOptions: Record<string, unknown> = {}) {
  const calls = { applySource: vi.fn(), setOption: vi.fn(), resetChartOverrides: vi.fn() };
  Object.assign(editor, {
    activeTab: { id: "t", name: "x.txt", source },
    editorRef: { current: null },
    options: {},
    compileOptions,
    effective: null,
    compileStatus: "ok",
    ...calls,
  });
  render(<SheetOptions open onClose={() => {}} />);
  return calls;
}

it("lets the chart's layout beat app defaults but not this chart's own overrides", () => {
  const source = "---\nbars_per_row: 6\n---\nC G";
  expect(mergeCompileOptions(source, { bars_per_row: 2, paper: "letter" })).toEqual({ paper: "letter" });
  expect(mergeCompileOptions(source, {}, { bars_per_row: 8 })).toEqual({ bars_per_row: 8 });
});

it("saves the layout on screen into the chart and drops the overrides", () => {
  const { applySource, resetChartOverrides } = open("C G", { font_size: "S" });
  fireEvent.click(screen.getByRole("button", { name: "Save in chart" }));
  const saved = applySource.mock.calls[0][0] as string;
  expect(saved).toContain("font_size: S\n");
  expect(saved).toContain("paper: a4\n");
  expect(saved.endsWith("C G")).toBe(true);
  expect(resetChartOverrides.mock.calls[0][0]).toContain("font_size");
});

it("edits a value the chart carries in the chart, not as an override", () => {
  const { applySource, setOption } = open("---\nfont_size: s\n---\nC G");
  expect((screen.getByRole("radio", { name: "S" }) as HTMLInputElement).checked).toBe(true);
  fireEvent.click(screen.getByRole("radio", { name: "XS" }));
  expect(applySource.mock.calls[0][0]).toBe("---\nfont_size: XS\n---\nC G");
  expect(setOption).not.toHaveBeenCalled();
});

it("finds the chart's layout below a comment instead of adding a second block", () => {
  const { applySource } = open("# capo later\n---\ntitle: T\nPaper: letter\n---\nC G");
  fireEvent.click(screen.getByRole("button", { name: "Save in chart" }));
  const saved = applySource.mock.calls[0][0] as string;
  expect(saved.startsWith("# capo later\n---\ntitle: T\nPaper: letter\n")).toBe(true);
  expect(saved.match(/^---$/gm)).toHaveLength(2);
  expect(saved).not.toContain("paper: a4");
});

it("edits the section title style in the chart when the chart carries a layout", () => {
  const { applySource, setOption } = open("---\nsection_style: bold\n---\nC G");
  fireEvent.click(screen.getByRole("tab", { name: "Page" }));
  expect((screen.getByRole("radio", { name: "Bold" }) as HTMLInputElement).checked).toBe(true);
  fireEvent.click(screen.getByRole("radio", { name: "Italic" }));
  expect(applySource.mock.calls[0][0]).toBe("---\nsection_style: italic\n---\nC G");
  expect(setOption).not.toHaveBeenCalled();
});
