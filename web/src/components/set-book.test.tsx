/** The compilation menu's "Export as one PDF": which songs are sent, in which order. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import { api } from "../api/client";
import { EditorProvider, useEditor } from "../app/store";
import * as utils from "../lib/utils";
import { DEFAULT_PREFERENCES } from "../preferences/schema";
import { HomeScreen } from "./HomeScreen";

function Probe() {
  return useEditor().ready ? (
    <HomeScreen onOpenEditor={vi.fn()} onOpenChart={vi.fn()} onEditInCompilation={vi.fn()} />
  ) : null;
}

const pass = () => act(async () => void (await new Promise((done) => setTimeout(done, 0))));
const exportSet = () => vi.mocked(api.exportSet);

beforeEach(async () => {
  localStorage.clear();
  vi.spyOn(api, "preferences").mockResolvedValue({
    exists: true,
    issues: [],
    preferences: {
      ...DEFAULT_PREFERENCES,
      autoCompile: false,
      chartOverrides: { "new.txt": { transpose: 2 } },
    },
  } as never);
  // Its delayed save would otherwise fail after the last test.
  vi.spyOn(api, "savePreferences").mockResolvedValue({ issues: [] } as never);
  vi.spyOn(api, "vocabulary").mockResolvedValue({} as never);
  vi.spyOn(api, "tree").mockResolvedValue({ folder: "/music", storage: "local", entries: [] } as never);
  const chart = (path: string, title: string, edited: number) => ({
    path, name: path, folder: "", title, artist: "", key: "", edited,
  });
  vi.spyOn(api, "library").mockResolvedValue({
    folder: "/music", folders: [], recent: [], counts: {},
    charts: [chart("old.txt", "Old", 1), chart("new.txt", "New", 2), chart("other.txt", "Other", 3)],
    compilations: [
      {
        id: "1", name: "Friday", charts: ["old.txt", "new.txt"], copies: [],
        breaks: [{ name: "Set 2", before: "new.txt" }, { name: "Encore", before: null }],
      },
      { id: "2", name: "Empty", charts: [], copies: [] },
    ],
  } as never);
  vi.spyOn(api, "readFile").mockImplementation(async (path) => ({ path, source: `${path} C\n` }) as never);
  vi.spyOn(api, "exportSet").mockResolvedValue({ blob: new Blob(["%PDF"]), filename: "x.pdf" });
  vi.spyOn(utils, "downloadBlob").mockImplementation(() => {});
  render(<EditorProvider><Probe /></EditorProvider>);
  await pass();
});
afterEach(() => vi.restoreAllMocks());

const openMenu = (book: string) => fireEvent.contextMenu(screen.getByTitle(book));
const openExport = (label = "Export as one PDF") =>
  fireEvent.click(screen.getByRole("menuitem", { name: label }));

it("sends every song in list order, with its own options, without the search filter", async () => {
  // The search hides a song from the list, not from the set.
  fireEvent.change(screen.getByTestId("home-search"), { target: { value: "Old" } });
  openMenu("Friday");
  openExport();
  expect(screen.getByRole("checkbox", { name: "Cover page" })).not.toBeChecked();
  expect(screen.getByRole("checkbox", { name: "Contents page" })).toBeChecked();
  expect(screen.getByRole("checkbox", { name: "Start each song on an odd page" })).not.toBeChecked();
  fireEvent.click(screen.getByRole("button", { name: "Export PDF" }));
  await pass();
  const [charts, , contents, title, , cover, odd] = exportSet().mock.calls[0];
  expect(charts.map((chart) => chart.name)).toEqual(["Old", "New"]); // the set order
  expect(charts[1]).toMatchObject({ source: "new.txt C\n", options: { transpose: 2 } });
  expect(charts[0].options.transpose).toBeUndefined();
  expect([contents, title, cover, odd]).toEqual([true, "Friday", false, false]);
  expect(utils.downloadBlob).toHaveBeenCalledWith(expect.anything(), "Friday.pdf");
  expect(screen.queryByTestId("set-book-dialog")).toBeNull();
});

it("sends the set breaks as contents headings", async () => {
  openMenu("Friday");
  openExport();
  fireEvent.click(screen.getByRole("button", { name: "Export PDF" }));
  await pass();
  expect(exportSet().mock.calls[0][4]).toEqual([{ at: 1, name: "Set 2" }, { at: 2, name: "Encore" }]);
});

it("remembers that the contents page was switched off", async () => {
  openMenu("Friday");
  openExport();
  fireEvent.click(screen.getByRole("checkbox", { name: "Contents page" }));
  fireEvent.click(screen.getByRole("button", { name: "Export PDF" }));
  await pass();
  expect(exportSet().mock.calls[0][2]).toBe(false);
  openMenu("Friday");
  openExport("Print set");
  expect(screen.getByRole("checkbox", { name: "Contents page" })).not.toBeChecked();
});

it("enables the cover and odd page starts on the same page and remembers them", async () => {
  openMenu("Friday");
  openExport();
  fireEvent.click(screen.getByRole("checkbox", { name: "Cover page" }));
  fireEvent.click(screen.getByRole("checkbox", { name: "Contents page" }));
  fireEvent.click(screen.getByRole("checkbox", { name: "Start each song on an odd page" }));
  fireEvent.click(screen.getByRole("button", { name: "Export PDF" }));
  await pass();
  const call = exportSet().mock.calls[0];
  expect([call[2], call[5], call[6]]).toEqual([false, true, true]);
  openMenu("Friday");
  openExport("Print set");
  expect(screen.getByRole("checkbox", { name: "Cover page" })).toBeChecked();
  expect(screen.getByRole("checkbox", { name: "Contents page" })).not.toBeChecked();
  expect(screen.getByRole("checkbox", { name: "Start each song on an odd page" })).toBeChecked();
});

it("shows the compilation features in a row of buttons and keeps them in the menu", async () => {
  expect(screen.queryByTestId("home-setbar")).toBeNull();
  fireEvent.click(screen.getByTitle("Friday"));
  expect(screen.getByRole("toolbar", { name: "Actions for Friday" })).toBeInTheDocument();
  fireEvent.click(screen.getByTestId("home-set-export-set"));
  expect(screen.getByTestId("set-book-dialog")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.queryByTestId("set-book-dialog")).toBeNull();
  openMenu("Friday");
  expect(screen.getByRole("menuitem", { name: "Export as one PDF" })).toBeInTheDocument();
  expect(screen.getByRole("menuitem", { name: "Print set" })).toBeInTheDocument();
  expect(screen.getByRole("menuitem", { name: "Print set list" })).toBeInTheDocument();
  expect(screen.getByRole("menuitem", { name: "Add break at end…" })).toBeInTheDocument();
});

it("offers nothing to export from an empty compilation", () => {
  openMenu("Empty");
  expect(screen.getByRole("menuitem", { name: "Export as one PDF" })).toBeDisabled();
  expect(screen.getByRole("menuitem", { name: "Print set" })).toBeDisabled();
  fireEvent.click(screen.getByTitle("Empty"));
  expect(screen.getByTestId("home-set-export-set")).toBeDisabled();
  expect(screen.getByTestId("home-set-print-set")).toBeDisabled();
  expect(screen.getByTestId("home-set-setlist")).toBeDisabled();
  expect(screen.getByTestId("home-set-break")).toBeDisabled();
});
