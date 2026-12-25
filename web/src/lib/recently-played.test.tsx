import { renderHook } from "@testing-library/react";
import type { LibraryChart } from "../api/types";
import { visibleCharts } from "./libraryOps";
import { movePlayed, playedAgo, readPlayed, usePlayTimer } from "./recentlyPlayed";

const hidden = (value: boolean) => {
  Object.defineProperty(document, "visibilityState", { configurable: true, value: value ? "hidden" : "visible" });
  document.dispatchEvent(new Event("visibilitychange"));
};

beforeEach(() => {
  localStorage.clear();
  vi.useFakeTimers();
  hidden(false);
});
afterEach(() => vi.useRealTimers());

it("counts a sheet after 30 seconds on screen, once per viewing", () => {
  const view = renderHook(({ path }) => usePlayTimer("/music", path, true), {
    initialProps: { path: "a.txt" },
  });
  vi.advanceTimersByTime(29_000);
  view.rerender({ path: "b.txt" });
  vi.advanceTimersByTime(29_000);
  expect(readPlayed("/music")).toEqual({});
  view.rerender({ path: "a.txt" });
  vi.advanceTimersByTime(20_000);
  hidden(true);
  vi.advanceTimersByTime(600_000);
  expect(readPlayed("/music")).toEqual({});
  hidden(false);
  vi.advanceTimersByTime(10_000);
  hidden(true);
  hidden(false);
  vi.advanceTimersByTime(60_000);
  expect(readPlayed("/music")["a.txt"].count).toBe(1);
  view.rerender({ path: "b.txt" });
  view.rerender({ path: "a.txt" });
  vi.advanceTimersByTime(30_000);
  expect(readPlayed("/music")["a.txt"].count).toBe(2);
  expect(readPlayed("/elsewhere")).toEqual({});
});

it("does not count a sheet that never appeared", () => {
  renderHook(() => usePlayTimer("/music", "a.txt", false));
  vi.advanceTimersByTime(60_000);
  expect(readPlayed("/music")).toEqual({});
});

it("keeps the history when a folder is renamed", () => {
  localStorage.setItem("chordc.played:/music", JSON.stringify({ "Gig/a.txt": { at: 5, count: 3 } }));
  movePlayed("/music", (path) => path.replace(/^Gig\//, "Set/"));
  expect(readPlayed("/music")).toEqual({ "Set/a.txt": { at: 5, count: 3 } });
});

it("gives a renamed chart its own history, not that of a deleted one with the new name", () => {
  const played = { "a.txt": { at: 5, count: 3 }, "b.txt": { at: 1, count: 9 } };
  localStorage.setItem("chordc.played:/music", JSON.stringify(played));
  movePlayed("/music", (path) => (path === "a.txt" ? "b.txt" : path));
  expect(readPlayed("/music")).toEqual({ "b.txt": { at: 5, count: 3 } });
});

it("sorts by last played, and reversed puts neglected songs first", () => {
  const charts = ["Never", "Old", "New"].map(
    (title) => ({ path: title, title, key: "", edited: 0 }) as LibraryChart,
  );
  const played = { Old: { at: 1, count: 9 }, New: { at: 2, count: 1 } };
  const order = (direction: "asc" | "desc") =>
    visibleCharts(charts, [], { kind: "all" }, "any", "", { field: "played", direction }, [], played)
      .map((chart) => chart.title);
  expect(order("desc")).toEqual(["New", "Old", "Never"]);
  expect(order("asc")).toEqual(["Never", "Old", "New"]);
});

it("says how long ago by the calendar", () => {
  const now = new Date(2026, 5, 15, 9).getTime();
  const ago = (days: number) => playedAgo(new Date(2026, 5, 15 - days, 22).getTime(), now);
  expect([0, 1, 3, 7, 21, 59, 60, 400].map(ago)).toEqual([
    "Today", "Yesterday", "3 days ago", "1 week ago", "3 weeks ago", "8 weeks ago",
    "1 month ago", "1 year ago",
  ]);
});
