/** Where two viewer features meet. */
import { act, fireEvent, render, renderHook, screen } from "@testing-library/react";
import { api } from "../api/client";
import type { CompileResult } from "../api/types";
import { useSheetCache } from "./prefetch";
import { SectionChips } from "./SectionChips";
import { SongViewer } from "./SongViewer";
import { setViewOption } from "./viewOptions";

const sections = [0, 1].map((page) => ({ page, title: `Part ${page + 1}`, top: 0, bottom: 20 }));
const song = { status: "ready", source: "G", compileOptions: {}, pdf: new ArrayBuffer(1), compile: { pageSize: { width: 600, height: 800 }, sections }, error: null, key: "G", current: true };
const opened = vi.hoisted(() => vi.fn());
vi.mock("./useSong", () => ({ useSong: () => song }));
vi.mock("./SheetPage", () => ({
  usePdf: () => ({ doc: { numPages: 4 }, from: song.pdf, error: null }),
  SheetPage: ({ pageNumber }: { pageNumber: number }) => (
    <div className="sheet-page" data-testid={`page${pageNumber}`}>
      <canvas />
      <button type="button" className="chord-spot" aria-label={`Chord ${pageNumber}`} onClick={() => opened(pageNumber)} />
    </div>
  ),
}));
const editor = { toast: vi.fn(), activeTab: null, tabs: [], preferences: { chartDefaults: {}, chartOverrides: {} } };
vi.mock("../app/store", () => ({ useEditor: () => editor }));

const rect = (top: number, height: number, left = 0, width = 525) =>
  ({ top, bottom: top + height, left, right: left + width, width, height }) as DOMRect;

beforeEach(() => {
  window.localStorage.clear();
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(private report: (entries: unknown[]) => void) {}
      observe() {
        this.report([{ contentRect: { width: 1200, height: 700 } }]);
      }
      disconnect() {}
    },
  );
  HTMLCanvasElement.prototype.getContext = () => null;
});
afterEach(() => vi.unstubAllGlobals());

/** Four pages in two pairs, 712 apart, on a screen 724 high. */
function pairs() {
  setViewOption("two-pages", true);
  setViewOption("halfturns", true);
  const view = render(
    <SongViewer path="One.txt" set={{ label: "Set", charts: [] }} shift={0} onShift={vi.fn()} onSelect={vi.fn()} onBack={vi.fn()} onEdit={vi.fn()} />,
  );
  const sheet = screen.getByRole("region", { name: "Sheet" });
  Object.defineProperty(sheet, "clientHeight", { value: 724 });
  Object.defineProperty(sheet, "scrollHeight", { value: 1436 });
  // Stage lock on a phone leaves a strip over the sheet.
  Object.defineProperty(sheet, "offsetTop", { value: 60 });
  sheet.getBoundingClientRect = () => rect(0, 724, 0, 1200);
  [1, 2, 3, 4].forEach((number) => {
    const page = screen.getByTestId(`page${number}`);
    const top = Math.floor((number - 1) / 2) * 712;
    Object.defineProperty(page, "offsetTop", { value: top });
    Object.defineProperty(page, "offsetHeight", { value: 700 });
    page.getBoundingClientRect = () => rect(top - sheet.scrollTop, 700, number % 2 ? 0 : 537);
  });
  return { sheet, tops: () => view.container.querySelectorAll(".half-turn-top") };
}

it("lays the next pair over this one for a half turn, even with a chord's shape open", () => {
  const { sheet, tops } = pairs();
  const popover = document.body.appendChild(document.createElement("div"));
  popover.className = "chord-popover";
  popover.setAttribute("role", "dialog");
  fireEvent.keyDown(document.body, { key: "PageDown" });
  popover.remove();
  expect(tops()).toHaveLength(2);
  expect((tops()[0].parentElement as HTMLElement).style.top).toBe("60px");
  expect(screen.getByText("Top of page 3 above the foot of page 2")).toBeInTheDocument();
  fireEvent.keyDown(document.body, { key: "PageDown" });
  expect(sheet.scrollTop).toBe(712);
});

it("leaves a held key to the viewer while half-page turns are on", () => {
  const { sheet, tops } = pairs();
  fireEvent.keyDown(document.body, { key: "PageDown", repeat: true });
  expect(tops()).toHaveLength(0);
  expect(sheet.scrollTop).toBe(712);
});

it("keeps a click on the previewed pages off the chords under them", () => {
  pairs();
  const chord = screen.getByRole("button", { name: "Chord 1" });
  const click = (clientX: number, clientY: number) => fireEvent.click(chord, { detail: 1, clientX, clientY });
  opened.mockClear();
  fireEvent.keyDown(document.body, { key: "PageDown" });
  click(100, 100);
  click(700, 100);
  expect(opened).not.toHaveBeenCalled();
  click(100, 600); // under the divider this page still shows
  expect(opened).toHaveBeenCalledTimes(1);
});

it("turns on a tap over a chord at either side, and leaves the chord to a tap in the middle", () => {
  const { tops } = pairs();
  const chord = screen.getByRole("button", { name: "Chord 1" });
  const tap = (x: number) => {
    const point = { touches: [{ clientX: x, clientY: 400 }], changedTouches: [{ clientX: x, clientY: 400 }] };
    fireEvent.touchStart(chord, point);
    return fireEvent.touchEnd(chord, point);
  };
  expect(tap(600)).toBe(true); // the click follows
  expect(tops()).toHaveLength(0);
  // An open chord shape closes on a press that is not on a chord.
  const pressed = vi.fn((event: Event) => (event.target as Element).matches(".chord-spot"));
  document.addEventListener("pointerdown", pressed);
  expect(tap(1100)).toBe(false); // no click
  document.removeEventListener("pointerdown", pressed);
  expect(tops()).toHaveLength(2);
  expect(pressed).toHaveReturnedWith(false);
});

it.each([
  ["a section chip", () => fireEvent.click(screen.getByRole("button", { name: "Part 1" }))],
  ["the page box", () => fireEvent.change(screen.getByRole("spinbutton", { name: "Page number" }), { target: { value: "2" } })],
  ["Home", () => fireEvent.keyDown(document.body, { key: "Home" })],
])("drops a pending half turn on going to a place with %s, even without scrolling", (_, jump) => {
  const { sheet, tops } = pairs();
  fireEvent.keyDown(document.body, { key: "PageDown" });
  act(() => void jump());
  expect([tops().length, sheet.scrollTop]).toEqual([0, 0]);
});

it.each([
  ["is-spread", 0],
  ["", 392],
])("jumping to a section keeps a pair that fits whole (%j)", (kind, expected) => {
  const node = document.createElement("div");
  node.innerHTML = `<div class="${kind}"><div class="sheet-page"></div></div>`;
  const page = node.querySelector<HTMLElement>(".sheet-page")!;
  Object.defineProperty(page, "offsetHeight", { value: 700 });
  Object.defineProperty(node, "clientHeight", { value: 724 });
  const section = (title: string) => ({ page: 0, title, top: 400, bottom: 420 });
  render(<SectionChips sections={[section("A"), section("B")]} scroller={{ current: node }} scale={1} />);
  fireEvent.click(screen.getByRole("button", { name: "A" }));
  expect(node.scrollTop).toBe(expected);
});

it("makes a sheet once when two ask for it at the same time", async () => {
  const compile = vi.spyOn(api, "compile").mockResolvedValue({ ok: true } as CompileResult);
  const { result } = renderHook(() => useSheetCache());
  // Up next asks with a signal, the prefetch of the same song without one.
  await act(() => Promise.all([result.current("G", "{}", new AbortController().signal), result.current("G", "{}")]));
  expect(compile).toHaveBeenCalledTimes(1);
  compile.mockRestore();
});
