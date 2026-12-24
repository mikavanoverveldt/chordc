import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { KeySuggestion } from "./KeySuggestion";
import { useEditor } from "../app/store";
import { parseFrontMatter } from "../lib/frontmatter";

vi.mock("../app/store", () => ({ useEditor: vi.fn() }));

const applySource = vi.fn();
function show(source: string, compiledTabId = "a") {
  vi.mocked(useEditor).mockReturnValue({
    activeTab: { id: "a", source },
    compiledTabId,
    compile: { keySuggestions: ["G", "Em"] },
    applySource,
  } as unknown as ReturnType<typeof useEditor>);
  return render(<KeySuggestion />);
}

afterEach(() => {
  cleanup();
  applySource.mockClear();
});

describe("key suggestion", () => {
  it("writes the pressed key into the chart", () => {
    show("G C D");
    expect(screen.getByText("Looks like G")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /set the key to Em/ }));
    expect(applySource).toHaveBeenCalledWith("---\nkey: Em\n---\n\nG C D", "Key set to Em");
  });

  it("reuses a front matter block that follows a comment", () => {
    show("# demo\n---\ntitle: T\n---\nG C D");
    fireEvent.click(screen.getByText("Looks like G"));
    const [written] = applySource.mock.calls[0] as [string];
    expect(written).toBe("# demo\n---\ntitle: T\nkey: G\n---\nG C D");
    expect(parseFrontMatter(written).fields.key).toBe("G");
  });

  it("hides once a key is written, or while another tab's compile is shown", () => {
    expect(show("---\nkey: G\n---\nG C D").container.textContent).toBe("");
    cleanup();
    expect(show("G C D", "b").container.textContent).toBe("");
  });
});
