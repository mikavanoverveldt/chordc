import { act, fireEvent, render, screen } from "@testing-library/react";
import { SongViewer } from "./SongViewer";
import { spreadWidth } from "./twoPageSpread";

const song = { status: "ready", source: "G", compileOptions: {}, pdf: new ArrayBuffer(1), compile: { pageSize: { width: 600, height: 800 } }, error: null, key: "G", current: true };
vi.mock("./useSong", () => ({ useSong: () => song }));
vi.mock("./SheetPage", () => ({
  // Drawn: page keys wait until the sheet on screen is this one (pedalNextSong).
  usePdf: () => ({ doc: { numPages: 3 }, from: song.pdf, error: null }),
  SheetPage: ({ pageNumber, width }: { pageNumber: number; width: number }) => (
    <div className="sheet-page" data-testid={`page${pageNumber}`} data-width={width} />
  ),
}));
const editor = { toast: vi.fn(), activeTab: null, tabs: [], preferences: { chartDefaults: {}, chartOverrides: {} } };
vi.mock("../app/store", () => ({ useEditor: () => editor }));

const wide = { width: 1200, height: 700 };
const paper = { width: 600, height: 800 };

it("fits a pair to the height, or to the width where that is tighter", () => {
  expect(spreadWidth(wide, paper, 2)).toBe(525);
  expect(spreadWidth({ width: 900, height: 700 }, paper, 4)).toBe(444);
});

it("keeps one column for one page, an upright screen or pages too small to read", () => {
  expect(spreadWidth(wide, paper, 1)).toBeNull();
  expect(spreadWidth({ width: 768, height: 900 }, paper, 2)).toBeNull();
  expect(spreadWidth({ width: 600, height: 300 }, paper, 2)).toBeNull();
});

it("pairs the pages on key 2, turns a pair at a time and remembers it", () => {
  window.localStorage.clear();
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(private report: (entries: unknown[]) => void) {}
      observe() {
        this.report([{ contentRect: wide }]);
      }
      disconnect() {}
    },
  );
  // jsdom does no layout: stand the pages where the grid (or the column) would.
  vi.spyOn(HTMLElement.prototype, "offsetTop", "get").mockImplementation(function (this: HTMLElement) {
    const index = Number(this.dataset.testid?.slice(4) ?? 1) - 1;
    return (this.parentElement?.classList.contains("is-spread") ? Math.floor(index / 2) : index) * 712;
  });
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(724);
  vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockReturnValue(1436);
  render(<SongViewer path="One.txt" set={{ label: "Set", charts: [] }} shift={0} onShift={vi.fn()} onSelect={vi.fn()} onBack={vi.fn()} onEdit={vi.fn()} />);
  const sheet = screen.getByRole("region", { name: "Sheet" });
  const pages = () => screen.getByTestId("page1").parentElement!;
  expect(pages()).not.toHaveClass("is-spread");

  act(() => void fireEvent.keyDown(window, { key: "2" }));
  expect(pages()).toHaveClass("is-spread");
  expect(window.localStorage.getItem("chordc.view.two-pages")).toBe("true");

  fireEvent.keyDown(window, { key: "PageDown" });
  expect(sheet.scrollTop).toBe(712);
  fireEvent.scroll(sheet);
  expect(screen.getByRole("spinbutton", { name: "Page number" })).toHaveValue(3);
  fireEvent.keyDown(window, { key: "PageUp" });
  expect(sheet.scrollTop).toBe(0);
});
