import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { api } from "../api/client";
import type { LibraryChart, LibraryResponse } from "../api/types";
import { QuickSwitcher } from "../components/QuickSwitcher";
import { findSongs, openQuickSwitcher } from "./quickSwitcher";

const chart = (title: string, artist: string, key: string, edited = 0) =>
  ({ path: `${title}.txt`, name: `${title}.txt`, title, artist, key, edited, folder: "" }) as LibraryChart;
const charts = [
  chart("Harbour Lights", "The Quays", "Bb", 1),
  chart("Cold Harbour", "Mira", "F#m", 3),
  chart("Slow Train", "Harbour Band", "Am", 2),
  chart("Amber", "Mira", "G", 0),
];
const titles = (query: string) => findSongs(charts, query).map((item) => item.title);

it("ranks title, then artist; needs every word; reads keys as typed or printed", () => {
  expect(titles("harb")).toEqual(["Harbour Lights", "Cold Harbour", "Slow Train"]);
  expect(titles("mira harbour")).toEqual(["Cold Harbour"]);
  expect(titles("am")).toEqual(["Amber", "Slow Train"]);
  expect(titles("B♭")).toEqual(["Harbour Lights"]);
  expect(titles("f#m")).toEqual(["Cold Harbour"]);
  expect(titles("")).toEqual(["Cold Harbour", "Slow Train", "Harbour Lights", "Amber"]);
});

it("opens on Ctrl+K; Enter opens the sheet and Shift+Enter edits", async () => {
  const library = { charts, folders: [], compilations: [] } as unknown as LibraryResponse;
  vi.spyOn(api, "library").mockResolvedValue(library);
  const onPick = vi.fn();
  render(<QuickSwitcher onPick={onPick} />);
  const ctrlK = () => fireEvent.keyDown(window, { key: "k", ctrlKey: true });

  // Not taken from the page: false means the browser's own Ctrl+K was stopped.
  expect(ctrlK()).toBe(false);
  const box = screen.getByRole("combobox");
  expect(box).toHaveFocus();
  await waitFor(() => expect(screen.getAllByRole("option")).toHaveLength(4));
  fireEvent.change(box, { target: { value: "harb" } });
  fireEvent.keyDown(box, { key: "ArrowDown" });
  fireEvent.keyDown(box, { key: "Enter" });
  expect(onPick).toHaveBeenLastCalledWith("Cold Harbour.txt", false, library);
  expect(screen.queryByRole("combobox")).toBeNull();

  ctrlK();
  await waitFor(() => screen.getAllByRole("option"));
  fireEvent.keyDown(screen.getByRole("combobox"), { key: "Enter", shiftKey: true });
  expect(onPick).toHaveBeenLastCalledWith("Cold Harbour.txt", true, library);
  ctrlK();
  ctrlK();
  expect(screen.queryByRole("combobox")).toBeNull();
});

it("can be opened from a button with what was already typed", async () => {
  vi.spyOn(api, "library").mockRejectedValue(new Error("offline"));
  render(<QuickSwitcher onPick={vi.fn()} />);
  openQuickSwitcher("train");
  expect(await screen.findByRole("alert")).toHaveTextContent("offline");
  expect(screen.getByRole("combobox")).toHaveValue("train");
});
