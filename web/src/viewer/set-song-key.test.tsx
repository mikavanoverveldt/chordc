import { act, fireEvent, render, screen } from "@testing-library/react";
import { api } from "../api/client";
import type { LibraryChart } from "../api/types";
import { inSetKey, KeepKey, keyedChart, withSetKeys } from "./setKey";

const toast = vi.fn();
vi.mock("../app/store", () => ({ useEditor: () => ({ toast }) }));
vi.mock("../api/client", () => ({ api: { keepKey: vi.fn() } }));

const chart = { path: "one.txt", name: "one.txt", title: "One", key: "D" } as LibraryChart;
const set = { label: "Friday", compilation: "f", charts: [] };

it("plays the set's key whatever the chart's own options say", () => {
  const options = { transpose: 2, key: "A", source_key: "D", nns: false };
  expect(inSetKey(options, { key: "F" })).toEqual({ key: "F", source_key: "D", nns: false });
  expect(inSetKey(options, { transpose: -3 })).toEqual({ transpose: -3, source_key: "D", nns: false });
  expect(inSetKey(options)).toBe(options);
});

it("lists a song under the set's key and gives its own back", () => {
  const [listed] = withSetKeys([chart], { "one.txt": { key: "F" } });
  expect(listed).toMatchObject({ key: "F", ownKey: "D" });
  expect(keyedChart(listed, { key: "G" })).toMatchObject({ key: "G", ownKey: "D" });
  expect(keyedChart(listed, null)).toEqual(chart);
});

it("offers to keep a changed key in a compilation only", async () => {
  vi.mocked(api.keepKey).mockResolvedValue({ ok: true, kept: { key: "F" } });
  const onKept = vi.fn();
  const props = { chart, source: "src", options: { transpose: 3 }, disabled: false, onKept };
  const { rerender } = render(<KeepKey {...props} set={{ label: "Songs", charts: [] }} shift={3} />);
  expect(screen.queryByRole("button")).toBeNull();
  rerender(<KeepKey {...props} set={set} shift={0} />);
  expect(screen.queryByRole("button")).toBeNull();
  rerender(<KeepKey {...props} set={set} shift={3} />);
  await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Keep for this set" })));
  expect(api.keepKey).toHaveBeenCalledWith({ id: "f", path: "one.txt", source: "src", options: { transpose: 3 } });
  expect(onKept).toHaveBeenCalledWith("one.txt", { key: "F" });
  expect(toast.mock.calls[0][0]).toBe("Kept F for One in Friday");

  // Undo of a first keep forgets it.
  await act(async () => toast.mock.calls[0][2].run());
  expect(api.keepKey).toHaveBeenLastCalledWith({ id: "f", path: "one.txt" });

  // A kept key can be let go.
  vi.mocked(api.keepKey).mockResolvedValue({ ok: true, kept: null });
  rerender(<KeepKey {...props} set={set} shift={0} chart={keyedChart(chart, { key: "F" })} />);
  await act(async () => void fireEvent.click(screen.getByRole("button", { name: /^Kept for this set/ })));
  expect(api.keepKey).toHaveBeenLastCalledWith({ id: "f", path: "one.txt" });
  expect(onKept).toHaveBeenLastCalledWith("one.txt", null);
});
