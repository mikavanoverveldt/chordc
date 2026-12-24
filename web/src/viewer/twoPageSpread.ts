/** Two pages side by side: when they fit, and how wide each one is drawn. */
import type { ViewItem } from "./viewOptions";

export const SPREAD_GAP = 12;
/** Narrower than this a page is hard to read from a music stand. */
const MIN_PAGE = 320;
/** A phone, either way up, never has the room: no menu entry there. */
const PHONE =
  "(pointer: coarse) and (max-width: 719.98px), (pointer: coarse) and (max-height: 499.98px)";

export const twoPageItem: ViewItem = {
  id: "two-pages",
  type: "toggle",
  label: "Two pages side by side",
  shortcut: "2",
  when: () => !window.matchMedia(PHONE).matches,
};

type Size = { width: number; height: number };

/** The width of each page of a pair fitted to the desk's height, or null to show one column. */
export function spreadWidth(desk: Size, page: Size, pageCount: number): number | null {
  if (pageCount < 2 || desk.width <= desk.height) return null;
  const width = Math.floor(
    Math.min((desk.height * page.width) / page.height, (desk.width - SPREAD_GAP) / 2),
  );
  return width >= MIN_PAGE ? width : null;
}
