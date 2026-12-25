import type { LibraryChart } from "../api/types";

type Timed = Pick<LibraryChart, "seconds" | "estimated">;

/** 3:45, or 1:02:03 from an hour up. */
export function formatDuration(seconds: number): string {
  const two = (value: number) => String(value).padStart(2, "0");
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds / 60) % 60;
  return `${hours ? `${hours}:${two(minutes)}` : minutes}:${two(seconds % 60)}`;
}

/** "3 songs · ~12:30 · 1 untimed"; "" for an empty set. */
export function setSummary(charts: Timed[]): string {
  if (!charts.length) return "";
  const timed = charts.filter((chart) => chart.seconds);
  const total = timed.reduce((sum, chart) => sum + chart.seconds!, 0);
  const untimed = charts.length - timed.length;
  return [
    `${charts.length} song${charts.length === 1 ? "" : "s"}`,
    total && `${timed.some((chart) => chart.estimated) ? "~" : ""}${formatDuration(total)}`,
    untimed && `${untimed} untimed`,
  ].filter(Boolean).join(" · ");
}
