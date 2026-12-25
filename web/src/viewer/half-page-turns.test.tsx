import { act, fireEvent, render, screen } from "@testing-library/react";
import { SongViewer } from "./SongViewer";
import { setViewOption } from "./viewOptions";

const song = { status: "ready", source: "G", compileOptions: {}, pdf: new ArrayBuffer(1), compile: { pageSize: {} }, error: null, key: "G", current: true };
vi.mock("./useSong", () => ({ useSong: () => song }));
vi.mock("./SheetPage", () => ({
  // Drawn: page keys wait until the sheet on screen is this one (pedalNextSong).
  usePdf: () => ({ doc: { numPages: 2 }, from: song.pdf, error: null }),
  SheetPage: () => (
    <div className="sheet-page">
      <canvas />
    </div>
  ),
}));
const editor = { toast: vi.fn(), activeTab: null, tabs: [], preferences: { chartDefaults: {}, chartOverrides: {} } };
vi.mock("../app/store", () => ({ useEditor: () => editor }));

const rect = (top: number, height: number, left = 0, width = 600) =>
  ({ top, bottom: top + height, left, right: left + width, width, height }) as DOMRect;

/** Two pages of `height`, 20 apart, on a screen 600 wide and 800 high. */
function show(height = 780) {
  const view = render(
    <SongViewer path="One.txt" set={{ label: "Set", charts: [] }} shift={0} onShift={vi.fn()} onSelect={vi.fn()} onBack={vi.fn()} onEdit={vi.fn()} />,
  );
  const sheet = screen.getByRole("region", { name: "Sheet" });
  Object.defineProperty(sheet, "clientHeight", { value: 800 });
  sheet.getBoundingClientRect = () => rect(0, 800);
  sheet.querySelectorAll<HTMLElement>(".sheet-page").forEach((page, index) => {
    const top = index * (height + 20);
    Object.defineProperty(page, "offsetTop", { value: top });
    Object.defineProperty(page, "offsetHeight", { value: height });
    page.getBoundingClientRect = () => rect(top - sheet.scrollTop, height);
  });
  const half = () => view.container.querySelector<HTMLElement>(".half-turn-top");
  return { sheet, half };
}

const press = (key: string) => fireEvent.keyDown(document.body, { key });
const tap = (node: Element, x: number) => {
  const point = { touches: [{ clientX: x, clientY: 400 }], changedTouches: [{ clientX: x, clientY: 400 }] };
  fireEvent.touchStart(node, point);
  return fireEvent.touchEnd(node, point);
};

beforeEach(() => {
  window.localStorage.clear();
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  HTMLCanvasElement.prototype.getContext = () => null;
  setViewOption("halfturns", true);
});
afterEach(() => vi.unstubAllGlobals());

it("shows the top of the next page first, and turns on the second press", () => {
  const { sheet, half } = show();
  press("PageDown");
  expect(sheet.scrollTop).toBe(0);
  expect(half()!.style.height).toBe("390px"); // the middle of this page
  expect(screen.getByText("Top of page 2 above the foot of page 1")).toBeInTheDocument();
  press("PageDown");
  expect(half()).toBeNull();
  expect(sheet.scrollTop).toBe(800);
});

it("takes the half turn back, and drops it when the sheet is scrolled", () => {
  const { sheet, half } = show();
  press(" ");
  press("ArrowLeft");
  expect([half(), sheet.scrollTop]).toEqual([null, 0]);
  press("ArrowRight");
  sheet.scrollTop = 30;
  fireEvent.scroll(sheet);
  expect(half()).toBeNull();
});

it("reads a tall page to its foot before showing the next", () => {
  const { sheet, half } = show(1200);
  press("PageDown");
  expect([half(), sheet.scrollTop]).toEqual([null, 400]); // its foot, at the foot of the screen
  press("PageDown");
  expect(half()).not.toBeNull();
});

it("turns on a tap at either side, not in the middle", () => {
  const { sheet, half } = show();
  tap(sheet, 300);
  expect(half()).toBeNull();
  expect(tap(sheet, 550)).toBe(false); // no click or double-tap zoom after it
  expect(half()).not.toBeNull();
  tap(sheet, 550);
  expect(sheet.scrollTop).toBe(800);
  act(() => void fireEvent.scroll(sheet));
  tap(sheet, 50);
  expect(sheet.scrollTop).toBeLessThan(800);
});

it("leaves a key another control has used alone", () => {
  const { half } = show();
  const list = document.body.appendChild(document.createElement("div"));
  list.addEventListener("keydown", (event) => event.preventDefault());
  fireEvent.keyDown(list, { key: "ArrowDown" });
  list.remove();
  expect(half()).toBeNull();
});

it("leaves turns and taps alone while off", () => {
  setViewOption("halfturns", false);
  const { sheet, half } = show();
  expect(tap(sheet, 550)).toBe(true);
  press("PageDown");
  expect([half(), sheet.scrollTop]).toEqual([null, 800]);
});
