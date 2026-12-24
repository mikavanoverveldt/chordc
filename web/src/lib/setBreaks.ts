/** Named dividers ("Set 2", "Break", "Encore") between the songs of a compilation. */
import type { SetBreak } from "../api/types";

/** `charts` in the order `order` lists their paths. */
export function inRunningOrder<T extends { path: string }>(charts: T[], order: string[]): T[] {
  const rank = new Map(order.map((path, index) => [path, index]));
  return [...charts].sort((left, right) => (rank.get(left.path) ?? 0) - (rank.get(right.path) ?? 0));
}

/** `breaks` with the one at `index` one song up or down; unchanged at either end. */
export function stepBreak(
  breaks: SetBreak[],
  index: number,
  step: -1 | 1,
  order: string[],
): SetBreak[] {
  const { before } = breaks[index];
  const at = before === null ? order.length : order.indexOf(before);
  const to = Math.max(0, Math.min(order.length, at + step));
  if (to === at) return breaks;
  return breaks.map((item, i) => (i === index ? { ...item, before: order[to] ?? null } : item));
}

/** What to offer as the next divider's name. */
export function nextBreakName(breaks: SetBreak[]): string {
  const numbers = breaks.map((item) => Number(/^set (\d+)$/i.exec(item.name)?.[1] ?? 1));
  return `Set ${Math.max(1, ...numbers) + 1}`;
}
