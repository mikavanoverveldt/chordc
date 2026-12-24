/** `chords: F G Em Am` in the library search: charts playing it, in any key. */
import { useEffect, useState } from "react";
import { api } from "../../api/client";
import type { LibraryResponse } from "../../api/types";
import { EmptyState } from "./parts";

const PREFIX = /^\s*chords\s*:/i;

type Answer = {
  chords: string;
  library: LibraryResponse | null;
  /** Path to the names of the sections that play the progression. */
  matches: Record<string, string[]>;
  error: string;
};

/** Kept for the session, so coming back to the library shows the rows at once. */
let last: Answer = { chords: "", library: null, matches: {}, error: "" };

/** `null` unless the query asks for chords. */
export function useProgressionSearch(query: string, library: LibraryResponse | null) {
  const chords = PREFIX.test(query) ? query.replace(PREFIX, "").trim() : null;
  const [answer, setAnswer] = useState(last);

  useEffect(() => {
    if (chords === null || !library) return;
    let live = true;
    const done = (matches: Answer["matches"], error: string) => {
      if (live) setAnswer((last = { chords, library, matches, error }));
    };
    // Wait for a pause in the typing.
    const timer = window.setTimeout(() => {
      api.search(chords).then(
        (found) => done(found.matches, ""),
        (failure: Error) => done({}, failure.message),
      );
    }, 200);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [chords, library]);

  if (chords === null) return null;
  return { ...answer, asked: chords, pending: answer.chords !== chords || answer.library !== library };
}

/** Which sections of a found chart play it. */
export function FoundIn({ sections }: { sections?: string[] }) {
  if (!sections?.length) return null;
  const names = sections.join(", ");
  return (
    <span className="home-row-found" title={`Found in ${names}`}>
      <span className="sr-only">Found in </span>
      {names}
    </span>
  );
}

/** In place of the table when a chord search has no rows. */
export function ProgressionEmpty({
  search,
  narrowed,
  onClear,
}: {
  search: NonNullable<ReturnType<typeof useProgressionSearch>>;
  /** A folder, compilation or key also limits the rows. */
  narrowed: boolean;
  onClear: () => void;
}) {
  if (search.pending) {
    return <div className="home-state" role="status">Searching…</div>;
  }
  return (
    <EmptyState
      title={search.error ? "Search by chords" : "No charts match."}
      actions={
        <button type="button" className="button primary" onClick={onClear}>
          Clear search
        </button>
      }
    >
      <span>
        {search.error ||
          `Nothing${narrowed ? " in this view" : ""} plays ${search.asked}, in any key.`}
      </span>
    </EmptyState>
  );
}
