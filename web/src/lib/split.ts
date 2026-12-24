/**
 * Geometry for the editor/preview splitter.
 *
 * The store keeps a percentage so it survives layout changes, but the visible
 * constraint is a pixel minimum: neither pane may become narrower than 280 px.
 */

export const SPLIT_MIN_PANE_PX = 280;
export const SPLIT_HANDLE_PX = 6;
export const SPLIT_DEFAULT_PCT = 50;

export interface SplitBounds {
  min: number;
  max: number;
}

export function splitBounds(
  containerPx: number,
  minPanePx: number = SPLIT_MIN_PANE_PX,
): SplitBounds {
  if (!Number.isFinite(containerPx) || containerPx <= 0) return { min: 20, max: 80 };
  const min = (minPanePx / containerPx) * 100;
  if (min >= SPLIT_DEFAULT_PCT) return { min: SPLIT_DEFAULT_PCT, max: SPLIT_DEFAULT_PCT };
  return { min: Math.ceil(min - 1e-6), max: Math.floor(100 - min + 1e-6) };
}

export function clampSplitPct(
  pct: number,
  containerPx: number,
  minPanePx: number = SPLIT_MIN_PANE_PX,
): number {
  const { min, max } = splitBounds(containerPx, minPanePx);
  if (!Number.isFinite(pct)) return SPLIT_DEFAULT_PCT;
  return Math.min(max, Math.max(min, Math.round(pct)));
}

export function splitPctFromX(
  clientX: number,
  rect: { left: number; width: number },
  minPanePx: number = SPLIT_MIN_PANE_PX,
): number {
  if (!Number.isFinite(rect.width) || rect.width <= 0) return SPLIT_DEFAULT_PCT;
  return clampSplitPct(((clientX - rect.left) / rect.width) * 100, rect.width, minPanePx);
}
