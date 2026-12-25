import { formatDuration, setSummary } from "./duration";

it("formats minutes and hours", () => {
  expect([formatDuration(5), formatDuration(225), formatDuration(3723)]).toEqual(["0:05", "3:45", "1:02:03"]);
});

it("totals a set, marking estimates and counting untimed songs", () => {
  expect(setSummary([{ seconds: 225 }, { seconds: 100, estimated: true }, { seconds: null }]))
    .toBe("3 songs · ~5:25 · 1 untimed");
  expect(setSummary([{ seconds: 225 }])).toBe("1 song · 3:45");
  expect(setSummary([{}, {}])).toBe("2 songs · 2 untimed");
  expect(setSummary([])).toBe("");
});
