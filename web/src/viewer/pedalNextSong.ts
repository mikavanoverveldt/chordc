/** A page-turner pedal or key carries on into the neighbouring song of the set. */
import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";
import type { LibraryChart } from "../api/types";
import { songTitle } from "./SongList";

/** Scrolling this little would only move the desk's padding, so it counts as the end. */
const SLACK = 16;
const HINT_MS = 2000;

export function usePedalNextSong({
  path,
  previous,
  next,
  ready,
  scroller,
  onSelect,
}: {
  path: string;
  previous: LibraryChart | undefined;
  next: LibraryChart | undefined;
  /** The sheet on screen is this song's, or it has none to show. */
  ready: boolean;
  scroller: RefObject<HTMLDivElement | null>;
  onSelect: (path: string) => void;
}) {
  const [hint, setHint] = useState<{ path: string; text: string } | null>(null);
  /** The song being turned back to, which opens at its end. */
  const atEnd = useRef<string | null>(null);
  /** The last fresh press changed song, so its repeats are spent. */
  const turned = useRef(false);

  useLayoutEffect(() => {
    if (atEnd.current !== path) atEnd.current = null;
    else if (ready && scroller.current) {
      scroller.current.scrollTop = scroller.current.scrollHeight;
      atEnd.current = null;
    }
  }, [path, ready, scroller]);

  useEffect(() => {
    if (!hint) return;
    const timer = window.setTimeout(() => setHint(null), HINT_MS);
    return () => window.clearTimeout(timer);
  }, [hint]);

  /** True if the key is used up here and the sheet must not scroll. */
  const press = (direction: 1 | -1, repeat: boolean) => {
    const node = scroller.current;
    // Still held from the song before: the new one stays where it opened.
    if (repeat && turned.current) return true;
    turned.current = false;
    // Until the new sheet is up, what shows is still the last song's.
    if (!ready || !node) return true;
    const edge =
      direction > 0
        ? node.scrollTop + node.clientHeight >= node.scrollHeight - SLACK
        : node.scrollTop <= SLACK;
    const other = direction > 0 ? next : previous;
    // A held key stops at the end of the song.
    if (!edge || repeat || !other) return false;
    if (direction < 0) atEnd.current = other.path;
    setHint({ path: other.path, text: `${direction > 0 ? "Next" : "Previous"}: ${songTitle(other)}` });
    turned.current = true;
    onSelect(other.path);
    return true;
  };

  return { press, hint: hint?.path === path ? hint.text : "" };
}
