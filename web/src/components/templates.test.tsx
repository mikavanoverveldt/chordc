/** New chart from a ready form, and from a chart marked as a template. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import { api } from "../api/client";
import { EditorProvider, useEditor, type EditorContextValue } from "../app/store";
import { DEFAULT_PREFERENCES } from "../preferences/schema";
import { editFrontMatter } from "../lib/templates";
import { NewChartDialog } from "./NewChartDialog";

let editor: EditorContextValue;
let files: Map<string, string>;
const MINE = "# our set\n---\ntitle: Set opener\nartist: The Band\nkey: Em\ntemplate: yes\ndate: 2020-01-01\n---\nEm D\n";

function Probe() {
  editor = useEditor();
  return editor.ready ? <NewChartDialog /> : null;
}

const pass = () => act(async () => void (await new Promise((done) => setTimeout(done, 0))));
const pick = (label: string, value: string) =>
  fireEvent.change(screen.getByRole("combobox", { name: label }), { target: { value } });
const create = async () => {
  fireEvent.click(screen.getByRole("button", { name: "Create" }));
  await pass();
};

beforeEach(async () => {
  localStorage.clear();
  files = new Map([["mine.txt", MINE]]);
  vi.spyOn(api, "preferences").mockResolvedValue({
    exists: true, issues: [], preferences: { ...DEFAULT_PREFERENCES, autoCompile: false },
  } as never);
  vi.spyOn(api, "vocabulary").mockResolvedValue({} as never);
  vi.spyOn(api, "tree").mockImplementation(async () => ({
    folder: "/music", storage: "local",
    entries: [...files.keys()].map((path) => ({ path, name: path, kind: "file" })),
  }) as never);
  vi.spyOn(api, "library").mockResolvedValue({
    charts: [{ path: "mine.txt", title: "Set opener", key: "Em", template: true }],
  } as never);
  vi.spyOn(api, "blob").mockImplementation(async (_path, options) => {
    const body = options!.body as { source: string; options: { key: string } };
    return { blob: { text: async () => body.source.replace(/key: \w+/, `key: ${body.options.key}`) } } as never;
  });
  vi.spyOn(api, "create").mockImplementation(async (path, source) => {
    files.set(path, source!);
    return { path, kind: "file" } as never;
  });
  vi.spyOn(api, "readFile").mockImplementation(
    async (path) => ({ path, source: files.get(path)!, revision: "1" }) as never,
  );
  vi.spyOn(api, "writeFile").mockImplementation(async (path, source) => {
    files.set(path, source);
    return { path, revision: "2" } as never;
  });
  render(<EditorProvider><Probe /></EditorProvider>);
  await pass();
  act(() => editor.setNewChartOpen(true));
  await pass();
});
afterEach(() => vi.restoreAllMocks());

it("starts a form in its usual key, or the one picked", async () => {
  pick("Start from", "form:Rhythm changes");
  expect(screen.getByRole("combobox", { name: "Key" })).toHaveValue("Bb");
  pick("Start from", "form:Minor blues");
  expect(screen.getByRole("combobox", { name: "Key" })).toHaveValue("Am");
  pick("Key", "F#m");
  await create();
  const chart = files.get("Untitled Chart.txt")!;
  expect(chart).toContain("title: Untitled Chart\nkey: F#m\n");
  expect(chart).toContain("F7 E7 Am7 E7");
});

it("starts from my template as written, as a song of its own", async () => {
  pick("Start from", "mine:mine.txt");
  expect(screen.getByRole("combobox", { name: "Key" })).toHaveValue("");
  fireEvent.change(screen.getByRole("textbox", { name: "Title" }), { target: { value: "New song" } });
  await create();
  expect(api.blob).not.toHaveBeenCalled();
  expect(files.get("New song.txt")).toBe(
    "# our set\n---\ntitle: New song\nartist: The Band\nkey: Em\n---\nEm D\n",
  );
});

it("marks and unmarks a chart without touching the rest of it", async () => {
  await act(async () => editor.markTemplate("mine.txt", false));
  expect(files.get("mine.txt")).toBe(MINE.replace("template: yes\n", ""));
  await act(async () => editor.markTemplate("mine.txt", true));
  expect(files.get("mine.txt")).toContain("date: 2020-01-01\ntemplate: yes\n---\nEm D\n");
  // Comments stay ahead of a block that has to be added.
  expect(editFrontMatter("# c\nC G\n", { template: "yes" })).toBe("# c\n---\ntemplate: yes\n---\n\nC G\n");
});
