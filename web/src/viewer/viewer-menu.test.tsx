import { act, fireEvent, render, renderHook, screen } from "@testing-library/react";
import { SongViewer } from "./SongViewer";
import { viewItems } from "./viewMenu";
import { setViewOption, useViewOption, type ViewItem } from "./viewOptions";

const song = { status: "ready", source: "G", compileOptions: {}, pdf: null, compile: null, error: null, key: "G", current: true };
vi.mock("./useSong", () => ({ useSong: () => song }));
vi.mock("./SheetPage", () => ({ usePdf: () => ({ doc: null, from: null, error: null }), SheetPage: () => null }));
const editor = {
  toast: vi.fn(),
  activeTab: null,
  tabs: [{ path: "One.txt", source: "G" }],
  preferences: { chartDefaults: {}, chartOverrides: {} },
};
vi.mock("../app/store", () => ({ useEditor: () => editor }));
vi.mock("../api/client", () => ({ api: { compile: () => new Promise(() => {}) } }));
vi.mock("./viewMenu", () => ({ viewItems: [] }));

const run = vi.fn();
const Part = () => {
  const [big] = useViewOption("big", false);
  return <p>{big ? "big is on" : "big is off"}</p>;
};
const fakes: ViewItem[] = [
  { id: "big", type: "toggle", label: "Big chords", shortcut: "g", Part },
  { id: "paper", type: "choice", label: "Paper", shortcut: "a", choices: [{ value: "white", label: "White" }, { value: "sepia", label: "Sepia" }] },
  { id: "go", type: "action", label: "Do it", shortcut: "d", run },
  { id: "never", type: "action", label: "Hidden", shortcut: "h", run, when: () => false },
];

const stored = (name: string) => window.localStorage.getItem(`chordc.view.${name}`);
const press = (key: string, more = {}, target: Element | Window = window) => fireEvent.keyDown(target, { key, ...more });
const trigger = () => screen.getByRole("button", { name: "View" });
const open = () => fireEvent.click(trigger());
const show = () =>
  render(<SongViewer path="One.txt" set={{ label: "Set", charts: [] }} shift={0} onShift={vi.fn()} onSelect={vi.fn()} onBack={vi.fn()} onEdit={vi.fn()} />);

beforeEach(() => {
  window.localStorage.clear();
  viewItems.length = 0;
  viewItems.push(...fakes);
  run.mockClear();
});

it("has no View button without items", () => {
  viewItems.length = 0;
  show();
  expect(screen.queryByRole("button", { name: "View" })).toBeNull();
});

it("lists the items that apply, keeps picks on this device and mounts an item's Part", () => {
  show();
  open();
  expect(screen.queryByRole("menuitem", { name: "Hidden" })).toBeNull();
  fireEvent.click(screen.getByRole("menuitemcheckbox", { name: "Big chords" }));
  expect(screen.queryByRole("menu")).toBeNull();
  expect(screen.getByText("big is on")).toBeInTheDocument();
  expect(stored("big")).toBe("true");
  open();
  expect(screen.getByRole("menuitemcheckbox")).toHaveAttribute("aria-checked", "true");
  expect(screen.getByRole("menuitemradio", { name: "White" })).toHaveAttribute("aria-checked", "true");
  fireEvent.click(screen.getByRole("menuitemradio", { name: "Sepia" }));
  expect(stored("paper")).toBe('"sepia"');
  open();
  fireEvent.click(screen.getByRole("menuitem", { name: "Do it" }));
  expect(run).toHaveBeenCalledWith(expect.objectContaining({ path: "One.txt" }));
  expect(trigger()).toHaveFocus(); // a click without detail counts as the keyboard
});

it("is walked with the keyboard and closed with Escape", () => {
  show();
  open();
  const box = screen.getByRole("menuitemcheckbox");
  expect(box).toHaveFocus();
  press("ArrowDown", {}, box);
  expect(screen.getByRole("menuitemradio", { name: "White" })).toHaveFocus();
  press("End", {}, document.activeElement!);
  expect(screen.getByRole("menuitem", { name: "Do it" })).toHaveFocus();
  press("Escape", {}, document.activeElement!);
  expect(screen.queryByRole("menu")).toBeNull();
  expect(trigger()).toHaveFocus();
});

it("runs shortcuts, but not while typing, held down, with Ctrl or behind a menu", () => {
  show();
  press("g");
  press("A", { shiftKey: true });
  press("d");
  press("h");
  expect([stored("big"), stored("paper")]).toEqual(["true", '"sepia"']);
  expect(run).toHaveBeenCalledTimes(1);
  press("g", { repeat: true });
  press("g", { ctrlKey: true });
  press("g", {}, screen.getByRole("searchbox"));
  open();
  press("g");
  expect(stored("big")).toBe("true");
});

it("still works when storage does not", () => {
  const no = () => {
    throw new Error("blocked");
  };
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(no);
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(no);
  const { result } = renderHook(() => useViewOption("zoomed", false));
  expect(result.current[0]).toBe(false);
  act(() => result.current[1](true));
  expect(result.current[0]).toBe(true);
});

it("falls back to the default for a stored value of another type", () => {
  window.localStorage.setItem("chordc.view.speed", "{broken");
  const { result } = renderHook(() => useViewOption("speed", 3));
  expect(result.current[0]).toBe(3);
  act(() => setViewOption("speed", "fast"));
  expect(result.current[0]).toBe(3);
});

it("adds what an item asks of the compiler, and follows the option", async () => {
  const { useSong } = await vi.importActual<typeof import("./useSong")>("./useSong");
  const items: ViewItem[] = [
    { id: "nns", type: "toggle", label: "Numbers", compile: (on) => (on ? { nns: true } : {}) },
    {
      id: "horn", type: "choice", label: "Instrument",
      choices: [{ value: "0", label: "Concert" }, { value: "2", label: ({ path }) => `Bb for ${path}` }],
      compile: (up, options) => ({ transpose: Number(options.transpose ?? 0) + Number(up) }),
    },
  ];
  const { result } = renderHook(() => useSong("One.txt", 1, items));
  expect(result.current.compileOptions).toEqual({ transpose: 1 });
  act(() => {
    setViewOption("nns", true);
    setViewOption("horn", "2");
  });
  expect(result.current.compileOptions).toEqual({ transpose: 3, nns: true });
  viewItems.push(...items);
  show();
  open();
  expect(screen.getByRole("menuitemradio", { name: "Bb for One.txt" })).toBeChecked();
});

it("keeps a value for an option whose default is null", () => {
  const { result } = renderHook(() => useViewOption<string | null>("last", null));
  act(() => result.current[1]("Two.txt"));
  expect(result.current[0]).toBe("Two.txt");
});

it("has no two real entries with one id or key, and none on a key of the viewer's", async () => {
  const real = (await vi.importActual<typeof import("./viewMenu")>("./viewMenu")).viewItems;
  const ids = real.map((item) => item.id);
  const keys = real.flatMap((item) => item.shortcut ?? []);
  expect(ids).toEqual([...new Set(ids)]);
  expect(keys).toEqual([...new Set(keys)]);
  for (const key of keys) expect(key).toMatch(/^[^A-Z +=0-]$/);
});
