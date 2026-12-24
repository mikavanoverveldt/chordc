/**
 * Pure scroll maths for the continuous PDF preview.
 *
 * Pages are stacked vertically with a fixed gap inside a scroll container that
 * has the same padding at the top and the bottom. Keeping the maths here makes
 * zoom anchoring and the `n / N` indicator testable without a browser.
 */

export const PREVIEW_GAP = 20;
export const PREVIEW_PADDING = 24;

export type ScrollAnchor = {
  /** 1-based page that owns the top of the viewport. */
  page: number;
  /** How far into that page, from 0 (top) to 1 (next page top). */
  ratio: number;
};

export function clampPage(page: number, total: number): number {
  if (!Number.isFinite(page)) return 1;
  return Math.min(Math.max(1, Math.round(page)), Math.max(1, total));
}

export function pageStride(pageHeight: number, gap = PREVIEW_GAP): number {
  return pageHeight + gap;
}

export function pageTop(
  page: number,
  pageHeight: number,
  gap = PREVIEW_GAP,
  padding = PREVIEW_PADDING,
): number {
  return padding + (page - 1) * pageStride(pageHeight, gap);
}

export function scrollTopForPage(
  page: number,
  pageHeight: number,
  total: number,
  gap = PREVIEW_GAP,
  padding = PREVIEW_PADDING,
): number {
  return Math.max(0, pageTop(clampPage(page, total), pageHeight, gap, padding) - padding);
}

/** Page whose vertical centre is closest to the viewport centre. */
export function pageAtScroll(
  scrollTop: number,
  viewportHeight: number,
  pageHeight: number,
  total: number,
  gap = PREVIEW_GAP,
  padding = PREVIEW_PADDING,
): number {
  if (total <= 0 || pageHeight <= 0) return 1;
  const centre = scrollTop + viewportHeight / 2;
  const index = Math.floor((centre - padding) / pageStride(pageHeight, gap));
  return clampPage(index + 1, total);
}

/** Remember the page and the relative position inside it before a zoom. */
export function scrollAnchor(
  scrollTop: number,
  viewportHeight: number,
  pageHeight: number,
  total: number,
  gap = PREVIEW_GAP,
  padding = PREVIEW_PADDING,
): ScrollAnchor {
  const page = pageAtScroll(scrollTop, viewportHeight, pageHeight, total, gap, padding);
  const top = pageTop(page, pageHeight, gap, padding) - padding;
  const ratio = pageHeight > 0
    ? Math.min(1, Math.max(0, (scrollTop - top) / pageStride(pageHeight, gap)))
    : 0;
  return { page, ratio };
}

/** Restore the position recorded by `scrollAnchor` after the pages resize. */
export function scrollTopForAnchor(
  anchor: ScrollAnchor,
  pageHeight: number,
  total: number,
  gap = PREVIEW_GAP,
  padding = PREVIEW_PADDING,
): number {
  const top = pageTop(clampPage(anchor.page, total), pageHeight, gap, padding) - padding;
  return Math.max(0, top + anchor.ratio * pageStride(pageHeight, gap));
}
