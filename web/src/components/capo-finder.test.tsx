import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { CapoFinder } from "./CapoFinder";

const editor = {
  compileOptions: {},
  options: {} as Record<string, unknown>,
  effective: null,
  editorRef: { current: null },
  applySource: vi.fn(),
  setOption: vi.fn(),
  resetOption: vi.fn(),
};
vi.mock("../app/store", () => ({ useEditor: () => editor }));
vi.mock("../api/client", () => ({
  api: {
    capo: async () => ({
      frets: [
        { capo: 3, shapes: [{ name: "C", level: 0 }, { name: "F", level: 1 }] },
        { capo: 0, shapes: [{ name: "Eb", level: 2 }] },
      ],
    }),
  },
}));
afterEach(() => { cleanup(); vi.clearAllMocks(); });

test("picking a fret writes the capo and turns capo shapes on", async () => {
  render(<CapoFinder source={"---\nkey: Eb\n---\nEb Ab\n"} />);
  fireEvent.click(await screen.findByRole("button", { name: /Capo 3/ }));
  expect(editor.applySource).toHaveBeenCalledWith("---\nkey: Eb\ncapo: 3\n---\nEb Ab\n", "Capo 3 applied");
  expect(editor.setOption).toHaveBeenCalledWith("capo_shapes", true);
});

test("picking no capo removes it and drops the override", async () => {
  render(<CapoFinder source={"---\ncapo: 3\n---\nEb Ab\n"} />);
  fireEvent.click(await screen.findByRole("button", { name: /No capo/ }));
  expect(editor.applySource).toHaveBeenCalledWith("---\n---\nEb Ab\n", "Capo removed");
  expect(editor.resetOption).toHaveBeenCalledWith("capo_shapes");
});

test("a capo without capo shapes is not shown as no capo", async () => {
  render(<CapoFinder source={"---\ncapo: 3\n---\nEb Ab\n"} />);
  const none = await screen.findByRole("button", { name: /No capo/ });
  expect(none.getAttribute("aria-current")).toBeNull();
});
