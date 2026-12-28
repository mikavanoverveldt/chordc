import { act, fireEvent, render, screen } from "@testing-library/react";
import { api } from "../api/client";
import type { LibraryChart } from "../api/types";
import { MissingKeysDialog, withKey } from "./MissingKeysDialog";

const toast = vi.fn();
vi.mock("../app/store", () => ({
  useEditor: () => ({ tabs: [], toast, inDrive: false, preferences: {} }),
}));
afterEach(() => vi.restoreAllMocks());

const chart = (name: string, guess?: LibraryChart["guess"]) =>
  ({ path: name, name, title: name, folder: "", key: "", guess }) as LibraryChart;

it("adds the key to existing front matter, also below comment lines", () => {
  expect(withKey("# set 1\n---\ntitle: A\n---\nC\n", "C")).toBe("# set 1\n---\ntitle: A\nkey: C\n---\nC\n");
  expect(withKey("C G\n", "C")).toBe("---\nkey: C\n---\n\nC G\n");
});

it("writes only the ticked charts, with the edited key", async () => {
  vi.spyOn(api, "readFile").mockImplementation(async (path) => ({ path, source: "C G\n", revision: "r" }) as never);
  const write = vi.spyOn(api, "writeFile").mockResolvedValue({} as never);
  const written = vi.fn();
  render(
    <MissingKeysDialog
      charts={[
        chart("sure.txt", { key: "C", confidence: "sure" }),
        chart("unsure.txt", { key: "F", confidence: "unsure", other: "C" }),
        chart("edited.txt", { key: "G", confidence: "likely", other: "D" }),
        chart("words.txt"),
      ]}
      onClose={vi.fn()}
      onWritten={written}
    />,
  );
  fireEvent.change(screen.getByLabelText("Key for edited.txt"), { target: { value: "x" } });
  expect(screen.getByRole("button", { name: "Add key to 2 charts" })).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Key for edited.txt"), { target: { value: "Em" } });
  await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Add key to 2 charts" })));
  expect(write.mock.calls.map(([path, source]) => [path, source.split("\n")[1]])).toEqual([
    ["edited.txt", "key: Em"],
    ["sure.txt", "key: C"],
  ]);
  expect(written).toHaveBeenCalled();
});
