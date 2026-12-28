/** Click on the sheet -> the exact piece of source that drew it. */
import type { SourceSpot } from "../api/types";

/** The box at or nearest to a point (page units), within `slop`; the smallest wins a tie. */
export function spotAt(spots: SourceSpot[], x: number, y: number, slop: number) {
  let best: SourceSpot | undefined;
  let bestDistance = slop;
  let bestArea = Infinity;
  for (const spot of spots) {
    const distance = Math.hypot(
      Math.max(spot.x0 - x, 0, x - spot.x1),
      Math.max(spot.y0 - y, 0, y - spot.y1),
    );
    const area = (spot.x1 - spot.x0) * (spot.y1 - spot.y0);
    if (distance < bestDistance || (distance === bestDistance && area < bestArea)) {
      best = spot;
      bestDistance = distance;
      bestArea = area;
    }
  }
  return best;
}

/**
 * Where the spot is in the source as it stands now. The sheet can be older than
 * the text, so the nearest line that still has the words there wins.
 */
export function locate(source: string, spot: SourceSpot) {
  const lines = source.split("\n");
  const at = spot.col - 1;
  const holds = (line: number) => lines[line - 1]?.slice(at, at + spot.length) === spot.text;
  for (let away = 0; away < lines.length; away += 1) {
    for (const line of [spot.line - away, spot.line + away]) {
      if (holds(line)) return { line, column: spot.col, length: spot.length };
    }
  }
  const moved = lines[spot.line - 1]?.indexOf(spot.text) ?? -1;
  return moved < 0
    ? { line: spot.line, column: 1, length: 0 }
    : { line: spot.line, column: moved + 1, length: spot.length };
}
