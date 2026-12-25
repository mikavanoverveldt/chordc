import { fireEvent, render, screen } from "@testing-library/react";
import { SheetOptions } from "./SheetOptions";

const editor: Record<string, unknown> = {};
vi.mock("../app/store", () => ({ useEditor: () => editor }));

beforeAll(() => {
  HTMLDialogElement.prototype.showModal ??= function showModal(this: HTMLDialogElement) { this.open = true; };
});

function open(options: Record<string, unknown> = {}, effective: Record<string, unknown> = {}) {
  const calls = { setOption: vi.fn(), setOptions: vi.fn(), resetOption: vi.fn(), resetChartOverrides: vi.fn() };
  Object.assign(editor, {
    activeTab: { id: "t", name: "x.txt", source: "C G" },
    editorRef: { current: null },
    options,
    compileOptions: options,
    effective: { options: effective },
    compileStatus: "ok",
    ...calls,
  });
  render(<SheetOptions open onClose={() => {}} />);
  fireEvent.click(screen.getByRole("tab", { name: "Chord notation" }));
  return calls;
}

const german = (name: "Off" | "On") =>
  screen.getByRole("radiogroup", { name: "German notes (H and B)" })
    .querySelectorAll("input")[name === "Off" ? 0 : 1];

it("sets and resets German reading and writing together", () => {
  const { setOptions, resetChartOverrides } = open({ note_writing: "german" });
  fireEvent.click(german("On"));
  expect(setOptions).toHaveBeenCalledWith({ note_reading: "german", note_writing: "german" });
  fireEvent.click(screen.getByRole("button", { name: "Reset German notes (H and B)" }));
  expect(resetChartOverrides).toHaveBeenLastCalledWith(["note_reading", "note_writing"]);
  fireEvent.click(screen.getByRole("button", { name: "Reset section" }));
  expect(resetChartOverrides).toHaveBeenLastCalledWith(["note_reading", "note_writing"]);
});

it("selects neither German choice when a config file sets only one of the two", () => {
  open({}, { note_reading: { value: "german" }, note_writing: { value: "international" } });
  expect(german("Off").checked || german("On").checked).toBe(false);
});

it("offers the number style only with Nashville numbers on", () => {
  open();
  expect(screen.queryByRole("radiogroup", { name: "Number style" })).toBeNull();
});

it("clears the hidden number style when Nashville numbers is reset", () => {
  const { resetChartOverrides } = open({ nns: false, nns_numerals: "roman" });
  fireEvent.click(screen.getByRole("button", { name: "Reset section" }));
  expect(resetChartOverrides).toHaveBeenLastCalledWith(["nns", "nns_numerals"]);
  fireEvent.click(screen.getByRole("button", { name: "Reset Nashville numbers" }));
  expect(resetChartOverrides).toHaveBeenLastCalledWith(["nns", "nns_numerals"]);
});

it("changes the number style and the diagram instrument", () => {
  const { setOption } = open({ nns: true });
  fireEvent.click(screen.getByRole("radio", { name: "I IV V" }));
  expect(setOption).toHaveBeenCalledWith("nns_numerals", "roman");
  fireEvent.change(screen.getByRole("combobox", { name: "Diagram instrument" }), { target: { value: "bass5" } });
  expect(setOption).toHaveBeenCalledWith("diagram_dict", "bass5");
});
