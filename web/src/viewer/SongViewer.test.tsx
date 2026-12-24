import { act, fireEvent, render, screen } from "@testing-library/react";
import { downloadExport } from "../lib/export";
import { printSheet } from "./printSheet";
import { SongViewer } from "./SongViewer";

const song = {
  status: "ready",
  source: "G",
  compileOptions: {} as Record<string, unknown>,
  pdf: null as ArrayBuffer | null,
  compile: null,
  error: null as string | null,
  key: "Bb",
  current: true,
};
vi.mock("./useSong", () => ({ useSong: () => song }));
const drawn = { doc: null as object | null, from: null as ArrayBuffer | null, error: null };
vi.mock("./SheetPage", () => ({ usePdf: () => drawn, SheetPage: () => null }));
vi.mock("./printSheet", () => ({ printSheet: vi.fn(), removePrintSheet: vi.fn() }));
vi.mock("../app/store", () => ({ useEditor: () => ({ toast: vi.fn(), activeTab: null }) }));
vi.mock("../lib/export", async (actual) => ({
  ...(await actual<typeof import("../lib/export")>()),
  downloadExport: vi.fn(async () => ({ filename: "a.pdf", size: 1 })),
}));

const chart = (title: string, artist: string, key: string) =>
  ({ path: `${title}.txt`, name: `${title}.txt`, title, artist, key }) as never;
const set = {
  label: "Saturday set",
  charts: [chart("One", "Ann", "Bb"), chart("Two", "Bo", "F#m"), chart("Three", "Cy", "")],
};

function view(shift = 0) {
  const props = { onShift: vi.fn(), onSelect: vi.fn(), onBack: vi.fn(), onEdit: vi.fn() };
  render(<SongViewer path="One.txt" set={set} shift={shift} {...props} />);
  return props;
}
const press = (key: string, target: Element | Window = window) => fireEvent.keyDown(target, { key });
const listButton = () => screen.getByRole("button", { name: /song list$/ });
const has = (name: string | RegExp) => screen.queryByRole("button", { name }) !== null;

beforeEach(() => {
  window.localStorage.clear();
  song.compileOptions = {};
  song.error = null;
  song.status = "ready";
  song.current = true;
  song.pdf = drawn.from = null;
  drawn.doc = null;
  vi.mocked(printSheet).mockClear();
});

it("shows the key with real signs, the shift and Reset, and no play button", () => {
  const props = view(2);
  expect(screen.getByRole("group", { name: "Key" })).toHaveTextContent("Key B♭+2Reset");
  fireEvent.click(screen.getByRole("button", { name: "Key up a semitone" }));
  fireEvent.click(screen.getByRole("button", { name: "Reset" }));
  expect(props.onShift.mock.calls).toEqual([[3], [0]]);
  expect(has(/play/i)).toBe(false);
});

it("locks the key with Nashville numbers on", () => {
  song.compileOptions = { nns: true };
  view();
  expect(screen.getByRole("button", { name: "Key down a semitone" })).toBeDisabled();
  expect(screen.getByRole("group", { name: "Key" })).toHaveAttribute(
    "title",
    "Nashville numbers do not change with the key",
  );
});

it("hides and shows the song list with the button and Ctrl+B, and remembers it", () => {
  view();
  const ctrlB = (target: Element | Window = window) => fireEvent.keyDown(target, { key: "b", ctrlKey: true });
  expect(listButton()).toHaveAccessibleName("Hide song list");
  expect(ctrlB(screen.getByRole("searchbox"))).toBe(false);
  expect(listButton()).toHaveAccessibleName("Show song list");
  expect(listButton()).toHaveAttribute("aria-pressed", "false");
  expect(screen.queryByRole("complementary")).toBeNull();
  expect(has("Back to library")).toBe(true);
  expect(has("Next song: Two")).toBe(true);
  expect(window.localStorage.getItem("chordc.viewer.listHidden")).toBe("1");
  fireEvent.click(listButton());
  expect(screen.getByRole("complementary")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Export" }));
  ctrlB();
  expect(listButton()).toHaveAttribute("aria-pressed", "true");
});

it("searches the set, moves through rows with arrows and ignores keys while typing", () => {
  const props = view();
  const search = screen.getByRole("searchbox");
  press("0", search);
  press("ArrowDown", screen.getByRole("button", { name: /^One/ }));
  expect(props.onSelect).toHaveBeenLastCalledWith("Two.txt");
  fireEvent.change(search, { target: { value: "f♯" } });
  expect(has(/^Two/)).toBe(true);
  expect(has(/^One/)).toBe(false);
  fireEvent.change(search, { target: { value: "zz" } });
  expect(screen.getByText("No song here matches “zz”.")).toBeInTheDocument();
});

it("exports with the shown song's text and options", () => {
  song.compileOptions = { transpose: 2 };
  view(2);
  fireEvent.click(screen.getByRole("button", { name: "Export" }));
  fireEvent.click(screen.getByRole("menuitem", { name: "PDF" }));
  expect(downloadExport).toHaveBeenCalledWith({
    format: "pdf",
    source: "G",
    name: "One.txt",
    compileOptions: { transpose: 2 },
  });
});

it("prints with Ctrl+P from the song search, but not behind a menu", async () => {
  song.pdf = drawn.from = new ArrayBuffer(1);
  drawn.doc = { numPages: 1 };
  view();
  const search = screen.getByRole("searchbox");
  const print = () => fireEvent.keyDown(search, { key: "p", ctrlKey: true });
  fireEvent.click(screen.getByRole("button", { name: "Export" }));
  print();
  expect(printSheet).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Export" }));
  await act(async () => expect(print()).toBe(false));
  expect(printSheet).toHaveBeenCalledWith(drawn.doc);
});

it("waits for the sheet to match before Print and Export", () => {
  song.current = false;
  song.pdf = drawn.from = new ArrayBuffer(1);
  drawn.doc = { numPages: 1 };
  view();
  expect(screen.getByRole("button", { name: "Print" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Export" })).toBeDisabled();
});

it("shows a compilation set under its own icon", () => {
  const props = { onShift: vi.fn(), onSelect: vi.fn(), onBack: vi.fn(), onEdit: vi.fn() };
  const icon = () => document.querySelector(".viewer-set svg")?.innerHTML;
  const { rerender } = render(<SongViewer path="One.txt" set={set} shift={0} {...props} />);
  const folder = icon();
  rerender(<SongViewer path="One.txt" set={{ ...set, compilation: "1" }} shift={0} {...props} />);
  expect(icon()).not.toBe(folder);
});

it("says what is wrong and keeps the list and Edit usable", () => {
  song.status = "error";
  song.current = false;
  song.error = "Line 3: unknown chord";
  const props = view();
  expect(screen.getByRole("alert")).toHaveTextContent("Line 3: unknown chord");
  expect(screen.getByRole("button", { name: "Print" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Export" })).toBeDisabled();
  fireEvent.click(screen.getByRole("alert").querySelector("button")!);
  expect(props.onEdit).toHaveBeenCalled();
  expect(has(/^Two/)).toBe(true);
});

it("on touch, swipes to the next song but not when zoomed in sideways", () => {
  const media = window.matchMedia;
  window.matchMedia = ((query: string) => ({
    ...media(query),
    matches: query === "(pointer: coarse)",
  })) as typeof window.matchMedia;
  const props = view();
  const sheet = screen.getByRole("region", { name: "Sheet" });
  const swipe = () => {
    fireEvent.touchStart(sheet, { touches: [{ clientX: 300, clientY: 200 }] });
    fireEvent.touchEnd(sheet, { changedTouches: [{ clientX: 100, clientY: 210 }] });
  };
  swipe();
  expect(props.onSelect.mock.calls).toEqual([["Two.txt"]]);
  Object.defineProperty(sheet, "scrollWidth", { value: 500 });
  swipe();
  expect(props.onSelect).toHaveBeenCalledTimes(1);
  window.matchMedia = media;
});
