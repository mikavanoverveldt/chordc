import { describe, expect, it, vi } from "vitest";
import { EditorState } from "@codemirror/state";
import { EditorView, runScopeHandlers, showTooltip } from "@codemirror/view";
import { api } from "../api/client";
import { barLabel, findSections } from "../lib/outline";
import { chordHover } from "./chordHover";
import { completionOptions } from "./decorations";

Range.prototype.getClientRects ??= () => [] as unknown as DOMRectList; // jsdom has none

const vocabulary = {
  roots: [], qualities: [], navigation: [], directives: [], frontMatterKeys: [], sectionWords: ["Chorus"],
};

/** The line after accepting "Chorus", which replaces the word at its end. */
function accept(line: string): string {
  const option = completionOptions(vocabulary as never, false, line)[0];
  return line.replace(/[\w#:./-]*$/, "") + option.apply;
}

describe("accepting a section name", () => {
  it.each([
    ["@Chorus", "@Chorus"],
    ["@ Cho", "@ Chorus"],
    [": Chorus", ": Chorus"],
    ["b: Cho", "b: Chorus"],
    ["= Cho", "= Chorus"],
    ["+ Cho", "+ Chorus"],
    [">= Cho", ">= Chorus"],
    [":Cho", ": Chorus"],
    ["Cho", ": Chorus"],
  ])("%s becomes %s", (typed, result) => expect(accept(typed)).toBe(result));
});

it("labels written bars, with the played total when it differs", () => {
  const [verse, chorus] = findSections(": Verse\nC\n: Chorus\nF\n");
  const rows = [{ line: 2, bars: 7 }, { line: 4, bars: 1 }];
  const replays = [{ line: 2, bars: 3 }];
  expect(barLabel(verse, rows, replays)).toBe("7 bars (10 played)");
  expect(barLabel(chorus, rows, replays)).toBe("1 bar");
});

it("closes the chord card when a sheet, menu or dialog opens", async () => {
  vi.spyOn(api, "chordCard").mockResolvedValue({
    ok: true, start: 0, end: 2, name: "Am", notes: [], bass: null, degree: null, diagram: null,
  });
  const view = new EditorView({
    state: EditorState.create({ doc: "Am", selection: { anchor: 2 }, extensions: [chordHover(() => ({}))] }),
    parent: document.body,
  });
  const shown = () => view.state.facet(showTooltip).filter(Boolean);
  for (const role of ["dialog", "menu"]) {
    runScopeHandlers(view, new KeyboardEvent("keydown", { key: "i", altKey: true }), "editor");
    await vi.waitFor(() => expect(shown()).toHaveLength(1));
    const overlay = document.body.appendChild(document.createElement("div"));
    overlay.setAttribute("role", role);
    await vi.waitFor(() => expect(shown()).toHaveLength(0));
    overlay.remove();
  }
  view.destroy();
  vi.restoreAllMocks();
});
