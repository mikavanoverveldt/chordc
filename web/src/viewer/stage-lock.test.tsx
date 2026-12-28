import { act, fireEvent, render, screen } from "@testing-library/react";
import { SongViewer } from "./SongViewer";

const song = { status: "ready", source: "G", compileOptions: {}, pdf: null, compile: null, error: null, key: "G", current: true };
vi.mock("./useSong", () => ({ useSong: () => song }));
const sheetPdf = new ArrayBuffer(1);
const drawn: { from: ArrayBuffer | null } = { from: null };
vi.mock("./SheetPage", () => ({ usePdf: () => ({ doc: null, from: drawn.from, error: null }), SheetPage: () => null }));
const editor = { toast: vi.fn(), activeTab: null, tabs: [], preferences: { chartDefaults: {}, chartOverrides: {} } };
vi.mock("../app/store", () => ({ useEditor: () => editor }));

const onSelect = vi.fn();
const chart = (path: string) => ({ path, title: path, name: path, artist: "", key: "G", folder: "" });
const set = { label: "Set", charts: [chart("One"), chart("Two"), chart("Three")] };
const show = () =>
  render(<SongViewer path="Two" set={set as never} shift={0} onShift={vi.fn()} onSelect={onSelect} onBack={vi.fn()} onEdit={vi.fn()} />);
const press = (key: string, more = {}) => fireEvent.keyDown(window, { key, ...more });
const locked = () => document.documentElement.hasAttribute("data-stage-lock");
const lock = () => screen.getByRole("button", { name: /Leave full screen/ });

beforeEach(() => {
  window.localStorage.clear();
  onSelect.mockClear();
});
afterEach(() => vi.useRealTimers());

it("locks with F and leaves with Esc", () => {
  show();
  press("f");
  expect(locked()).toBe(true);
  press("Escape");
  expect(locked()).toBe(false);
});

it("leaves only when the lock is held for a second", () => {
  vi.useFakeTimers();
  show();
  press("f");
  fireEvent.pointerDown(lock(), { button: 0 });
  act(() => void vi.advanceTimersByTime(900));
  fireEvent.pointerUp(lock());
  fireEvent.click(lock(), { detail: 1 });
  act(() => void vi.advanceTimersByTime(900));
  expect(locked()).toBe(true);
  fireEvent.keyDown(lock(), { key: "Enter" });
  act(() => void vi.advanceTimersByTime(1000));
  expect(locked()).toBe(false);
});

/** A drawn sheet: until there is one, page keys wait (pedalNextSong). */
const draw = (pdf: ArrayBuffer | null) => {
  Object.assign(song, { pdf, compile: pdf && { pageSize: { width: 612, height: 792 } } });
  drawn.from = pdf;
};

it("turns past the sheet's ends into the neighbouring songs while locked", () => {
  draw(sheetPdf);
  show();
  press("f");
  press("PageDown");
  press("PageUp");
  press("PageDown", { repeat: true });
  expect(onSelect.mock.calls).toEqual([["Three"], ["One"]]);
  draw(null);
});

it("asks the desktop window for full screen and gives it back when the viewer goes", () => {
  const set_fullscreen = vi.fn();
  window.pywebview = { api: { set_fullscreen } };
  const { unmount } = show();
  press("f");
  unmount();
  expect(set_fullscreen.mock.calls).toEqual([[true], [false]]);
  expect(locked()).toBe(false);
  delete window.pywebview;
});

it("opens the song it turns back into at its end, once that sheet is drawn", () => {
  const props = { set: set as never, shift: 0, onShift: vi.fn(), onSelect, onBack: vi.fn(), onEdit: vi.fn() };
  draw(sheetPdf);
  const { rerender } = render(<SongViewer path="Two" {...props} />);
  const sheet = screen.getByRole("region", { name: "Sheet" });
  Object.defineProperty(sheet, "scrollHeight", { value: 900 });
  press("f");
  press("PageUp");
  draw(null);
  rerender(<SongViewer path="One" {...props} />);
  expect(sheet.scrollTop).toBe(0); // its sheet is not there yet
  draw(new ArrayBuffer(1));
  rerender(<SongViewer path="One" {...props} />);
  expect(sheet.scrollTop).toBe(900);
  draw(null);
});
