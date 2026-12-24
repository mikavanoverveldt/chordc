import type { LibraryChart } from "../api/types";

/** The list a song was opened from, in display order. */
export type SongSet = {
  label: string;
  charts: LibraryChart[];
  /** Id of the compilation this set is, if it is one. */
  compilation?: string;
  /** The compilation's note per song path. */
  notes?: Record<string, string>;
};
