import type { LibraryChart } from "../api/types";

/** The list a song was opened from, in display order. */
export type SongSet = {
  label: string;
  charts: LibraryChart[];
  /** Id of the compilation this set is, if it is one. */
  compilation?: string;
  /** That compilation's set order, which numbers the songs however they are listed. */
  order?: string[];
};
