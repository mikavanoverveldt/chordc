import type { LibraryChart } from "../../api/types";
import { formatDuration } from "../../lib/duration";

/** The library's Length cell; empty when the song is untimed. */
export function SongLength({ chart }: { chart: LibraryChart }) {
  const time = chart.seconds ? formatDuration(chart.seconds) : "";
  return (
    <span
      role="cell"
      className="home-col-time"
      title={time && chart.estimated ? "Estimated from tempo and bars" : undefined}
    >
      {time && chart.estimated ? (
        <>
          <span aria-hidden="true">~</span>
          <span className="sr-only">about </span>
        </>
      ) : null}
      {time}
    </span>
  );
}
