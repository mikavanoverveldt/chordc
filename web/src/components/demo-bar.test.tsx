import { act, fireEvent, render, screen } from "@testing-library/react";
import { EditorProvider, useEditor, type EditorContextValue } from "../app/store";
import type { TabsState } from "../app/tabs";
import { DEMOS } from "../lib/demos";
import { DemoBar } from "./DemoBar";

let editor: EditorContextValue;
function Probe() {
  editor = useEditor();
  return <DemoBar />;
}

const open = (index: number) => act(() => void editor.openDemo(DEMOS[index]));
const click = (name: RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const titles = () => editor.tabs.map((tab) => tab.name.replace(/\.txt$/, ""));

beforeEach(() => {
  localStorage.clear();
  vi.stubGlobal("fetch", () => new Promise(() => {}));
  render(
    <EditorProvider>
      <Probe />
    </EditorProvider>,
  );
});

afterEach(() => vi.unstubAllGlobals());

it("replaces an untouched demo in place, and keeps an edited one", () => {
  open(0);
  click(/^Next/);
  expect(titles()).toEqual([DEMOS[1].title]);
  act(() => editor.setSource(`${DEMOS[1].source}C\n`));
  expect(screen.getByRole("navigation").textContent).toContain(`Demo 2 of ${DEMOS.length}`);
  click(/^Next/);
  expect(titles()).toEqual([DEMOS[1].title, DEMOS[2].title]);
  // Back to the edited one: its text is no longer the demo's, so a fresh sheet opens.
  click(/^Previous/);
  expect(titles()).toEqual([DEMOS[1].title, `${DEMOS[1].title}-2`]);
});

it("activates a demo that is already open, dropping the untouched one in front", () => {
  open(1);
  open(0);
  click(/^Next/);
  expect(titles()).toEqual([DEMOS[1].title]);
  expect(editor.activeTab?.source).toBe(DEMOS[1].source);
});

it("shows no bar for another chart or a saved demo", () => {
  open(0);
  const tab = editor.activeTab!;
  // The provider spreads the tab store into the context; only its type leaves patchTab out.
  const { patchTab } = editor as unknown as Pick<TabsState, "patchTab">;
  act(() => patchTab(tab.id, { path: "mine.txt" }));
  expect(screen.queryByRole("navigation")).toBeNull();
  act(() => patchTab(tab.id, { path: null, sample: undefined }));
  expect(screen.queryByRole("navigation")).toBeNull();
  // A demo whose bundled text has changed since the tab was stored.
  act(() => patchTab(tab.id, { sample: true, savedSource: "old text" }));
  expect(screen.queryByRole("navigation")).toBeNull();
});

it("offers a new chart after the last demo, and nothing before the first", () => {
  open(0);
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Previous demo" }).disabled).toBe(true);
  open(DEMOS.length - 1);
  expect(screen.queryByRole("button", { name: /^Next/ })).toBeNull();
  click(/^New chart/);
  expect(editor.newChartOpen).toBe(true);
});
