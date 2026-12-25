import { afterEach, describe, expect, it, vi } from "vitest";
import { EditorState } from "@codemirror/state";
import { EditorView, runScopeHandlers, showTooltip } from "@codemirror/view";
import { api } from "../api/client";
import { chordHover } from "./chordHover";

const card = {
  ok: true as const,
  start: 0,
  end: 2,
  name: "Am",
  notes: [{ note: "A", interval: "1" }],
  bass: null,
  degree: { roman: "vi", key: "C" },
  diagram: null,
};

const press = (view: EditorView, key: string, altKey = false) =>
  runScopeHandlers(view, new KeyboardEvent("keydown", { key, altKey }), "editor");
const shown = (view: EditorView) => view.state.facet(showTooltip).filter(Boolean);

describe("chord card from the keyboard", () => {
  afterEach(() => vi.restoreAllMocks());

  it("opens on the chord before the cursor and closes on Escape", async () => {
    const ask = vi.spyOn(api, "chordCard").mockResolvedValue(card);
    const view = new EditorView({
      state: EditorState.create({
        doc: "Am G",
        selection: { anchor: 2 },
        extensions: [chordHover(() => ({ diagram_dict: "ukulele" }))],
      }),
      parent: document.body,
    });
    press(view, "i", true);
    await vi.waitFor(() => expect(shown(view)).toHaveLength(1));
    expect(ask).toHaveBeenCalledWith("Am G", 1, 2, { diagram_dict: "ukulele" });
    const dom = shown(view)[0]!.create(view).dom;
    expect(dom.textContent).toContain("vi in C");
    press(view, "Escape");
    expect(shown(view)).toHaveLength(0);
    view.destroy();
  });
});
