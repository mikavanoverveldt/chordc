import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import type { SheetChords } from "../api/types";
import { SongViewer } from "./SongViewer";

const shape = (frets: string) => ({ frets, of: "", svg: "<svg></svg>" });
const chord = (name: string) => ({
  name,
  notes: ["A", "C", "E"],
  bass: "",
  shapes: { guitar: shape("x02210"), ukulele: shape("2000"), mandolin: null },
});
const spot = (chord: number, x: number) => ({ page: 0, x, y: 10, w: 20, h: 20, chord });
const chords: SheetChords = {
  instrument: "guitar",
  chords: [chord("Am"), chord("F")],
  spots: [spot(0, 10), spot(1, 50), spot(0, 90)],
};
const pdf = new ArrayBuffer(1);
const song = {
  status: "ready",
  source: "Am F Am",
  compileOptions: {},
  pdf,
  compile: { chords, pageSize: { width: 600, height: 800 } },
  error: null,
  key: "C",
  current: true,
};
const doc = { numPages: 1 };
vi.mock("./useSong", () => ({ useSong: () => song }));
vi.mock("./SheetPage", () => ({
  usePdf: () => ({ doc, from: pdf, error: null }),
  SheetPage: ({ children }: { children?: ReactNode }) => <div className="sheet-page">{children}</div>,
}));
vi.mock("./printSheet", () => ({ printSheet: vi.fn(), removePrintSheet: vi.fn() }));
vi.mock("../app/store", () => ({ useEditor: () => ({ toast: vi.fn(), activeTab: null }) }));

const chart = (name: string) => ({ path: name, name, title: "", artist: "", key: "" });
const set = { label: "Set", charts: [chart("a.txt"), chart("b.txt")] as never };
const view = () => {
  const onSelect = vi.fn();
  const rest = { onShift: vi.fn(), onBack: vi.fn(), onEdit: vi.fn() };
  render(<SongViewer path="a.txt" set={set} shift={0} onSelect={onSelect} {...rest} />);
  return onSelect;
};
const spots = () => screen.getAllByRole("button", { name: /chord shape$/ });
const popover = () => screen.queryByRole("dialog");
const pressed = () => screen.getByRole("button", { pressed: true, name: /Guitar|Ukulele|Mandolin/ });

beforeEach(() => window.localStorage.clear());

it("shows the tapped chord and closes on the same chord, elsewhere and Escape", () => {
  view();
  expect(spots().map((button) => button.tabIndex)).toEqual([0, 0, -1]);
  fireEvent.click(spots()[0]);
  expect(popover()).toHaveAccessibleName("Am chord");
  expect(popover()).toHaveTextContent("A C E");
  expect(screen.getByRole("img", { name: "Guitar frets, low string first: x 0 2 2 1 0" })).toBeInTheDocument();
  fireEvent.click(spots()[1]);
  expect(popover()).toHaveAccessibleName("F chord");
  fireEvent.click(spots()[1]);
  expect(popover()).toBeNull();
  fireEvent.click(spots()[0]);
  fireEvent.pointerDown(popover()!);
  expect(popover()).not.toBeNull();
  fireEvent.pointerDown(screen.getByRole("region", { name: "Sheet" }));
  expect(popover()).toBeNull();
  fireEvent.click(spots()[0]);
  fireEvent.keyDown(document.body, { key: "Escape" });
  expect(popover()).toBeNull();
});

it("switches instrument, remembers it, and leaves the paging keys working", () => {
  view();
  fireEvent.click(spots()[0]);
  fireEvent.click(screen.getByRole("button", { name: "Mandolin" }));
  expect(popover()).toHaveTextContent("No Mandolin shape for this chord");
  fireEvent.click(spots()[1]);
  expect(pressed()).toHaveTextContent("Mandolin");
  expect(window.localStorage.getItem("chordc.viewer.instrument")).toBe("mandolin");
  // false: the viewer took the key, though a dialog of sorts is open
  expect(fireEvent.keyDown(window, { key: "PageDown" })).toBe(false);
});

it("on touch, swipes and double-taps that start on a chord still work", () => {
  const media = window.matchMedia;
  window.matchMedia = ((query: string) => ({
    ...media(query),
    matches: query === "(pointer: coarse)",
  })) as typeof window.matchMedia;
  const onSelect = view();
  const touch = (x: number) => {
    fireEvent.touchStart(spots()[0], { touches: [{ clientX: 300, clientY: 200 }] });
    return fireEvent.touchEnd(spots()[0], { changedTouches: [{ clientX: x, clientY: 200 }] });
  };
  touch(100);
  expect(onSelect.mock.calls).toEqual([["b.txt"]]);
  expect(touch(300)).toBe(true); // one tap: the click goes through
  expect(touch(300)).toBe(false); // the second of two: zoom, and no click
  window.matchMedia = media;
});
