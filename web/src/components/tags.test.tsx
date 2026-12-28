/** Tagging a selection: chips, filter, and unsaved text in an open tab. */
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { api } from "../api/client";
import { EditorProvider, useEditor, type EditorContextValue } from "../app/store";
import { chartTags } from "../lib/tags";
import { DEFAULT_PREFERENCES } from "../preferences/schema";
import { HomeScreen } from "./HomeScreen";

let files: Map<string, string>;
let editor: EditorContextValue;

function Probe() {
  editor = useEditor();
  return editor.ready ? <HomeScreen onOpenEditor={vi.fn()} onOpenChart={vi.fn()} onEditInCompilation={vi.fn()} /> : null;
}

const pass = () => act(async () => void (await new Promise((done) => setTimeout(done, 0))));

beforeEach(async () => {
  localStorage.clear();
  files = new Map([
    ["a.txt", "---\ntitle: A\ntags: swing\n---\n\nC\n"],
    ["b.txt", "---\ntitle: B\n---\n\nG\n"],
  ]);
  const read = (path: string) => ({ path, source: files.get(path)!, revision: files.get(path)! });
  vi.spyOn(api, "preferences").mockResolvedValue({
    exists: true, issues: [], preferences: { ...DEFAULT_PREFERENCES, autoCompile: false },
  } as never);
  vi.spyOn(api, "vocabulary").mockResolvedValue({} as never);
  vi.spyOn(api, "tree").mockResolvedValue({ folder: "/music", storage: "local", entries: [] } as never);
  vi.spyOn(api, "library").mockImplementation(async () => ({
    folder: "/music", folders: [], compilations: [], recent: [], counts: {},
    charts: [...files].map(([path, source]) => ({
      path, name: path, folder: "", title: path, artist: "", key: "", edited: 0,
      tags: chartTags(source),
    })),
  }) as never);
  vi.spyOn(api, "readFile").mockImplementation(async (path) => read(path) as never);
  vi.spyOn(api, "pollFile").mockImplementation(async (path) => read(path) as never);
  vi.spyOn(api, "writeFile").mockImplementation(async (path, source) => {
    files.set(path, source);
    return { path, revision: source } as never;
  });
  render(<EditorProvider><Probe /></EditorProvider>);
  await pass();
});
afterEach(() => vi.restoreAllMocks());

const row = (path: string) => screen.getByTestId(`home-chart-${path}`);

// The library remembers its selection between mounts, so this one goes first.
it("filters on a chip click without opening or selecting, and lets go again", async () => {
  fireEvent.click(within(row("a.txt")).getByRole("button", { name: "Filter by tag swing" }));
  await pass();
  expect(screen.queryByTestId("home-chart-b.txt")).toBeNull();
  expect(row("a.txt")).toHaveAttribute("aria-selected", "false");
  expect(screen.getByRole("combobox", { name: "Filter by tag" })).toHaveValue("swing");
  fireEvent.click(within(row("a.txt")).getByRole("button", { name: "Filter by tag swing" }));
  await pass();
  expect(row("b.txt")).toBeInTheDocument();
});

it("adds and removes tags on a selection, keeping unsaved text, and undoes it", async () => {
  await act(async () => void (await editor.openFile("b.txt")));
  act(() => editor.setSource(files.get("b.txt")! + "D\n"));
  fireEvent.click(row("a.txt"));
  fireEvent.click(row("b.txt"), { ctrlKey: true });
  await pass();
  fireEvent.click(screen.getByTestId("home-action-tags"));
  const dialog = within(screen.getByTestId("home-tags-dialog"));
  const swing = dialog.getByRole("checkbox", { name: /swing/ });
  expect(swing).toHaveProperty("indeterminate", true);
  fireEvent.change(dialog.getByLabelText("New tag"), { target: { value: "wedding" } });
  fireEvent.click(dialog.getByRole("button", { name: "Save" }));
  await pass();
  // The mixed box was left alone: b does not get "swing".
  expect(chartTags(files.get("a.txt")!)).toEqual(["swing", "wedding"]);
  expect(chartTags(files.get("b.txt")!)).toEqual(["wedding"]);
  expect(files.get("b.txt")).not.toContain("D");
  expect(chartTags(editor.activeTab!.source)).toEqual(["wedding"]);
  expect(editor.activeTab!.source).toContain("D\n");
  expect(editor.activeTab!.savedSource).toBe(files.get("b.txt"));

  const undo = editor.toasts.find((toast) => toast.action?.label === "Undo")!;
  await act(async () => void undo.action!.run());
  await pass();
  expect(files.get("a.txt")).toBe("---\ntitle: A\ntags: swing\n---\n\nC\n");
  expect(files.get("b.txt")).toBe("---\ntitle: B\n---\n\nG\n");
});
