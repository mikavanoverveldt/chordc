/** `chords:` in the library search shows what the server found, and where. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import { api } from "../../api/client";
import { EditorProvider, useEditor } from "../../app/store";
import { DEFAULT_PREFERENCES } from "../../preferences/schema";
import { HomeScreen } from "../HomeScreen";

function Probe() {
  return useEditor().ready ? <HomeScreen onOpenEditor={vi.fn()} onOpenChart={vi.fn()} onEditInCompilation={vi.fn()} /> : null;
}

const wait = (ms: number) => act(async () => void (await new Promise((done) => setTimeout(done, ms))));
const type = async (value: string) => {
  fireEvent.change(screen.getByTestId("home-search"), { target: { value } });
  await wait(300);
};

beforeEach(async () => {
  localStorage.clear();
  vi.spyOn(api, "preferences").mockResolvedValue({
    exists: true, issues: [], preferences: { ...DEFAULT_PREFERENCES, autoCompile: false },
  } as never);
  vi.spyOn(api, "vocabulary").mockResolvedValue({} as never);
  vi.spyOn(api, "tree").mockResolvedValue({ folder: "/music", storage: "local", entries: [] } as never);
  vi.spyOn(api, "library").mockResolvedValue({
    folder: "/music", folders: [], compilations: [], recent: [], counts: {},
    charts: ["Lantern Road", "Other"].map((title) => ({
      path: `${title}.txt`, name: `${title}.txt`, folder: "", title, artist: "", key: "", edited: 0,
    })),
  } as never);
  render(<EditorProvider><Probe /></EditorProvider>);
  await wait(0);
});
afterEach(() => vi.restoreAllMocks());

it("lists only the charts found, with their sections", async () => {
  const search = vi.spyOn(api, "search").mockResolvedValue({
    ok: true, matches: { "Lantern Road.txt": ["Verse", "Chorus"] },
  });
  await type("Chords: F G Em Am");
  expect(search).toHaveBeenLastCalledWith("F G Em Am");
  expect(screen.getByTestId("home-chart-Lantern Road.txt")).toHaveTextContent("Found in Verse, Chorus");
  expect(screen.queryByTestId("home-chart-Other.txt")).toBeNull();

  // An ordinary search is left alone.
  await type("oth");
  expect(screen.getByTestId("home-chart-Other.txt")).not.toHaveTextContent("Found in");
  expect(search).toHaveBeenCalledTimes(1);
});

it("says what is wrong with the chords, or that nothing plays them", async () => {
  const search = vi.spyOn(api, "search").mockRejectedValue(new Error("Type at least two different chords."));
  await type("chords: F");
  expect(screen.getByRole("status")).toHaveTextContent("Type at least two different chords.");
  search.mockResolvedValue({ ok: true, matches: {} });
  await type("chords: F G");
  expect(screen.getByRole("status")).toHaveTextContent("Nothing plays F G, in any key.");
  fireEvent.click(screen.getByRole("button", { name: "Clear search" }));
  expect(screen.getByTestId("home-chart-Other.txt")).toBeInTheDocument();
});
