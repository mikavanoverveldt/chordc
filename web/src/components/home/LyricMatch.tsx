import type { LibraryChart } from "../../api/types";
import { lyricMatch } from "../../lib/lyricSearch";
import { namesMatch } from "../../lib/libraryOps";

/** The line that made a chart match, when its title, artist, key and file name do not. */
export function LyricMatch({ chart, query }: { chart: LibraryChart; query: string }) {
  const match = namesMatch(chart, query) ? null : lyricMatch(chart, query);
  if (!match) return null;
  const [before, hit, after] = match;
  return (
    <span className="home-row-match" title={match.join("")}>
      <span className="sr-only">Matching line: </span>
      {before}
      <mark>{hit}</mark>
      {after}
    </span>
  );
}
