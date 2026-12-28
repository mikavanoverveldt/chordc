import { fireEvent, render, screen } from "@testing-library/react";
import { SheetOptions } from "./SheetOptions";

const editor: Record<string, unknown> = {};
vi.mock("../app/store", () => ({ useEditor: () => editor }));

beforeAll(() => {
  HTMLDialogElement.prototype.showModal ??= function showModal(this: HTMLDialogElement) { this.open = true; };
});

function open(source = "C G", options: Record<string, unknown> = {}) {
  const calls = { applySource: vi.fn(), setOption: vi.fn(), resetOption: vi.fn(), resetChartOverrides: vi.fn() };
  Object.assign(editor, {
    activeTab: { id: "t", name: "x.txt", source },
    editorRef: { current: null },
    options,
    compileOptions: options,
    effective: { options: {} },
    compileStatus: "ok",
    ...calls,
  });
  render(<SheetOptions open onClose={() => {}} />);
  return calls;
}

it("edits the kicker in the front matter", () => {
  const { applySource } = open("---\ntitle: Song\n---\nC G");
  const kicker = screen.getByRole("textbox", { name: "Kicker" });
  fireEvent.change(kicker, { target: { value: "From the album" } });
  fireEvent.blur(kicker);
  expect(applySource).toHaveBeenLastCalledWith("---\ntitle: Song\nkicker: From the album\n---\nC G", "Metadata updated");
});

it("toggles one page and the footer", () => {
  const { setOption } = open();
  fireEvent.click(screen.getByRole("checkbox", { name: "One page" }));
  expect(setOption).toHaveBeenCalledWith("one_page", true);
  fireEvent.click(screen.getByRole("tab", { name: "Page" }));
  const footer = screen.getByRole("checkbox", { name: "Footer" }) as HTMLInputElement;
  expect(footer.checked).toBe(true);
  fireEvent.click(footer);
  expect(setOption).toHaveBeenCalledWith("footer", false);
});

it("edits page numbers, the footer URL and the grid offsets", () => {
  const { setOption } = open("C G", { page_numbers: "1", footer_url: "site.test", offset_left: 84 });
  fireEvent.click(screen.getByRole("tab", { name: "Page" }));
  const numbers = screen.getByRole("combobox", { name: "Page numbers" }) as HTMLSelectElement;
  expect(numbers.value).toBe("1");
  fireEvent.change(numbers, { target: { value: "off" } });
  expect(setOption).toHaveBeenCalledWith("page_numbers", "off");
  const url = screen.getByRole("textbox", { name: "Footer URL" }) as HTMLInputElement;
  expect(url.value).toBe("site.test");
  fireEvent.change(url, { target: { value: "new.test" } });
  expect(setOption).toHaveBeenCalledWith("footer_url", "new.test");
  const left = screen.getByRole("spinbutton", { name: "Left grid offset (pt)" }) as HTMLInputElement;
  expect(left.value).toBe("84");
  fireEvent.change(left, { target: { value: "40" } });
  expect(setOption).toHaveBeenCalledWith("offset_left", 40);
});

it("sets the lyrics font size", () => {
  const { setOption } = open();
  fireEvent.click(screen.getByRole("tab", { name: "Fonts" }));
  const size = screen.getByRole("spinbutton", { name: "Lyrics font size (0 = auto)" });
  fireEvent.change(size, { target: { value: "18" } });
  expect(setOption).toHaveBeenCalledWith("lyrics_font_size", 18);
});
