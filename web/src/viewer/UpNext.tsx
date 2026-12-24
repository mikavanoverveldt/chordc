/** Under the sheet: where you are in the set and what to get ready for. */
import { prettyKey, songTitle } from "./SongList";
import type { SongSet } from "./types";
import { useSong } from "./useSong";

export function UpNext({
  set,
  path,
  shifts,
  ready,
  onSelect,
}: {
  set: SongSet;
  path: string;
  shifts?: Record<string, number>;
  /** The sheet on screen is done, so the next one can be made. */
  ready: boolean;
  onSelect: (path: string) => void;
}) {
  const index = set.charts.findIndex((chart) => chart.path === path);
  const next = set.charts[index + 1];
  const shift = (next && shifts?.[next.path]) || 0;
  // Sheet options and settings can move or respell a key, so ask the sheet itself.
  const sheet = useSong(ready && next ? next.path : null, shift);

  if (index < 0 || set.charts.length < 2) return null;
  const position = `${index + 1} / ${set.charts.length}`;
  if (!next) {
    return (
      <div className="viewer-upnext">
        <span>{position}</span>
        <span>· Last song</span>
      </div>
    );
  }
  // As in the bar over the sheet; until it is made, the chart's own key.
  const key = sheet.key || (shift ? "" : next.key);
  const details = [prettyKey(key), next.tempo, next.capo ? `Capo ${next.capo}` : ""]
    .filter(Boolean)
    .join(", ");
  return (
    <button type="button" className="viewer-upnext" onClick={() => onSelect(next.path)}>
      <span>{position}</span>
      <span>· Next:</span>
      <span className="viewer-upnext-title">{songTitle(next)}</span>
      {details && <span className="viewer-upnext-details">({details})</span>}
    </button>
  );
}
