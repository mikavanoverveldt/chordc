import { act, fireEvent, render, screen } from "@testing-library/react";
import { SongViewer } from "./SongViewer";

const song = {
  status: "ready",
  source: "G",
  compileOptions: {},
  pdf: null as ArrayBuffer | null,
  compile: null,
  error: null as string | null,
  key: "G",
  current: true,
};
vi.mock("./useSong", () => ({ useSong: () => song }));
const drawn = { doc: null as object | null, from: null as ArrayBuffer | null, error: null };
vi.mock("./SheetPage", () => ({ usePdf: () => drawn, SheetPage: () => null }));
vi.mock("../app/store", () => ({ useEditor: () => ({ toast: vi.fn() }) }));

const chart = (title: string) =>
  ({ path: `${title}.txt`, name: `${title}.txt`, title, artist: "", key: "" }) as never;
const set = { label: "Set", charts: [chart("One"), chart("Two"), chart("Three")] };

function view(path = "Two.txt") {
  const props = { onShift: vi.fn(), onSelect: vi.fn(), onBack: vi.fn(), onEdit: vi.fn() };
  const element = (at: string) => <SongViewer path={at} set={set} shift={0} {...props} />;
  const { rerender } = render(element(path));
  const sheet = screen.getByRole("region", { name: "Sheet" });
  // Two screens of song.
  Object.defineProperty(sheet, "clientHeight", { value: 500 });
  Object.defineProperty(sheet, "scrollHeight", { value: 1000 });
  return { onSelect: props.onSelect, sheet, open: (at: string) => rerender(element(at)) };
}
const press = (key: string, more = {}) => fireEvent.keyDown(window, { key, ...more });
const draw = () => (song.pdf = drawn.from = new ArrayBuffer(1));

beforeEach(() => {
  song.error = null;
  draw();
  drawn.doc = { numPages: 2 };
});

it.each(["PageDown", " ", "ArrowRight"])("%j goes on to the next song only from the end", (key) => {
  const { onSelect, sheet } = view();
  press(key);
  expect(onSelect).not.toHaveBeenCalled();
  expect(sheet.scrollTop).toBeGreaterThan(0);
  sheet.scrollTop = 500;
  press(key);
  expect(onSelect.mock.calls).toEqual([["Three.txt"]]);
});

it("never leaves the song on a held key", () => {
  const { onSelect, sheet } = view();
  sheet.scrollTop = 500;
  press("PageDown", { repeat: true });
  sheet.scrollTop = 0;
  press("PageUp", { repeat: true });
  expect(onSelect).not.toHaveBeenCalled();
});

it("does not page through the new song while the same press is still held", () => {
  const { onSelect, sheet, open } = view();
  sheet.scrollTop = 500;
  press("PageDown");
  draw();
  open("Three.txt");
  press("PageDown", { repeat: true });
  expect(sheet.scrollTop).toBe(0);
  press("PageDown");
  expect(sheet.scrollTop).toBeGreaterThan(0);
  expect(onSelect).toHaveBeenCalledTimes(1);
});

it("waits for the new sheet, then opens the previous song at its end and names it", () => {
  vi.useFakeTimers();
  const { onSelect, sheet, open } = view();
  press("PageUp");
  expect(onSelect.mock.calls).toEqual([["One.txt"]]);
  // Still loading: the old sheet is up, and more presses do nothing.
  song.pdf = null;
  open("One.txt");
  press("PageUp");
  press("PageDown");
  expect(onSelect).toHaveBeenCalledTimes(1);
  expect(sheet.scrollTop).toBe(0);
  draw();
  open("One.txt");
  expect(sheet.scrollTop).toBe(1000);
  expect(screen.getByText("Previous: One")).toBeInTheDocument();
  act(() => void vi.advanceTimersByTime(2000));
  expect(screen.queryByText("Previous: One")).toBeNull();
  vi.useRealTimers();
});

it("stays put at either end of the set, and passes a song that has no sheet", () => {
  const first = view("One.txt");
  press("PageUp");
  expect(first.onSelect).not.toHaveBeenCalled();
  song.error = "Line 3: unknown chord";
  song.pdf = null;
  first.open("Two.txt");
  first.sheet.scrollTop = 500;
  press("PageDown");
  expect(first.onSelect.mock.calls).toEqual([["Three.txt"]]);
});
