/** A compilation's running order: listed, numbered, moved and handed to the viewer. */
import { act, createEvent, fireEvent, render, screen, within } from "@testing-library/react";
import { api } from "../../api/client";
import { EditorProvider, useEditor } from "../../app/store";
import { LIBRARY_DRAG_TYPE } from "../../lib/drag";
import { DEFAULT_PREFERENCES } from "../../preferences/schema";
import { HomeScreen } from "../HomeScreen";
import { dropOrder, stepOrder } from "./setOrder";

const openChart = vi.fn();
let order: string[];

function Probe() {
  const editor = useEditor();
  return editor.ready ? <HomeScreen onOpenEditor={vi.fn()} onOpenChart={openChart} onEditInCompilation={vi.fn()} /> : null;
}

const pass = () => act(async () => void (await new Promise((done) => setTimeout(done, 0))));
const row = (path: string) => screen.getByTestId(`home-chart-${path}`);
const listed = () =>
  within(screen.getByTestId("home-table")).getAllByRole("row").map((item) => item.dataset.testid!.slice(11));

beforeEach(async () => {
  localStorage.clear();
  order = ["c.txt", "a.txt", "b.txt"];
  vi.spyOn(api, "preferences").mockResolvedValue({
    exists: true, issues: [], preferences: { ...DEFAULT_PREFERENCES, autoCompile: false },
  } as never);
  vi.spyOn(api, "vocabulary").mockResolvedValue({} as never);
  vi.spyOn(api, "tree").mockResolvedValue({ folder: "/music", storage: "local", entries: [] } as never);
  vi.spyOn(api, "library").mockImplementation(async () => ({
    folder: "/music", folders: [], recent: [], counts: {},
    compilations: [{ id: "1", name: "Gig", charts: order, copies: [] }],
    charts: ["a.txt", "b.txt", "c.txt"].map((path, edited) => ({
      path, name: path, folder: "", title: path[0].toUpperCase(), artist: "", key: "", edited,
    })),
  }) as never);
  vi.spyOn(api, "updateCompilation").mockImplementation(async (body) => {
    order = body.order!;
    return { ok: true } as never;
  });
  render(<EditorProvider><Probe /></EditorProvider>);
  await pass();
  fireEvent.click(screen.getByRole("button", { name: /Gig/ }));
});
afterEach(() => {
  // The library remembers where it was between visits.
  fireEvent.click(screen.getByTestId("home-all"));
  vi.restoreAllMocks();
});

it("lists the set in its own order and opens songs with that order", () => {
  expect(listed()).toEqual(["c.txt", "a.txt", "b.txt"]);
  expect(row("c.txt")).toHaveTextContent("1C");
  fireEvent.doubleClick(row("a.txt"));
  expect(openChart.mock.lastCall![1].charts.map((c: { path: string }) => c.path)).toEqual(order);
});

it("moves a row with Alt+Down, saves it and keeps the row focused", async () => {
  row("c.txt").focus();
  fireEvent.keyDown(row("c.txt"), { key: "ArrowDown", altKey: true });
  await pass();
  expect(api.updateCompilation).toHaveBeenLastCalledWith({ id: "1", order: ["a.txt", "c.txt", "b.txt"] });
  expect(listed()).toEqual(["a.txt", "c.txt", "b.txt"]);
  expect(row("c.txt")).toHaveFocus();
  expect(screen.getByText("Moved C to 2 of 3")).toBeInTheDocument();
});

it("moves a dragged row to where it is dropped", async () => {
  const data = { types: [LIBRARY_DRAG_TYPE], getData: () => JSON.stringify(["b.txt"]) };
  // jsdom lays nothing out: every row is at 0, so this is its upper half.
  const event = createEvent.drop(row("c.txt"), { dataTransfer: data });
  Object.defineProperty(event, "clientY", { value: -1 });
  fireEvent(row("c.txt"), event);
  await pass();
  expect(listed()).toEqual(["b.txt", "c.txt", "a.txt"]);
});

it("does not move songs while the list is sorted otherwise", () => {
  fireEvent.click(screen.getByRole("button", { name: "Title" }));
  expect(listed()).toEqual(["a.txt", "b.txt", "c.txt"]);
  expect(row("c.txt")).toHaveTextContent("1C");
  fireEvent.keyDown(row("a.txt"), { key: "ArrowDown", altKey: true });
  expect(api.updateCompilation).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Set order" }));
  expect(listed()).toEqual(order);
});

it("says so and shows the stored order when saving fails", async () => {
  vi.mocked(api.updateCompilation).mockRejectedValue(new Error("offline"));
  fireEvent.keyDown(row("c.txt"), { key: "ArrowDown", altKey: true });
  await pass();
  expect(listed()).toEqual(["c.txt", "a.txt", "b.txt"]);
});

it("steps and drops a block of songs together", () => {
  const five = ["a", "b", "c", "d", "e"];
  expect(stepOrder(five, ["b", "c"], -1)).toEqual(["b", "c", "a", "d", "e"]);
  expect(stepOrder(five, ["b", "c"], 1)).toEqual(["a", "d", "b", "c", "e"]);
  expect(stepOrder(five, ["a", "b"], -1)).toEqual(five);
  expect(stepOrder(five, ["e", "c"], 1)).toEqual(["a", "b", "d", "c", "e"]);
  expect(dropOrder(five, ["d", "a"], "b", true)).toEqual(["b", "a", "d", "c", "e"]);
  expect(dropOrder(five, ["a"], "a", true)).toEqual(five);
});
