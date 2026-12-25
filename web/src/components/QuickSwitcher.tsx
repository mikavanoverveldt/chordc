/** Ctrl+K: type to find any song in the library; Enter opens it, Shift+Enter edits it. */
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { api } from "../api/client";
import type { LibraryChart, LibraryResponse } from "../api/types";
import { errorMessage } from "../app/toasts";
import { findSongs, OPEN_EVENT } from "../lib/quickSwitcher";
import { prettyKey, songTitle } from "../viewer/SongList";
import { OPEN_OVERLAY } from "../viewer/viewOptions";
import { LibraryLoading } from "./home/parts";
import { Modal } from "./Modal";

type Pick = (path: string, edit: boolean, library: LibraryResponse) => void;

export function QuickSwitcher({ onPick }: { onPick: Pick }) {
  // null: closed. Otherwise what the box starts with.
  const [start, setStart] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      // On a Mac, Ctrl+K deletes to the end of the line: only Cmd+K there.
      const mod = event.metaKey || (event.ctrlKey && !/Mac/.test(navigator.platform));
      if (!mod || event.altKey || event.shiftKey || event.key.toLowerCase() !== "k") return;
      if (event.defaultPrevented) return;
      // The browser has its own Ctrl+K.
      event.preventDefault();
      if (document.querySelector('[data-testid="quick-switcher"]')) setStart(null);
      else if (!document.querySelector(OPEN_OVERLAY)) setStart("");
    };
    const onOpen = (event: Event) => setStart((event as CustomEvent<string>).detail);
    window.addEventListener("keydown", onKey);
    window.addEventListener(OPEN_EVENT, onOpen);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(OPEN_EVENT, onOpen);
    };
  }, []);

  if (start === null) return null;
  return <Finder start={start} onClose={() => setStart(null)} onPick={onPick} />;
}

function Finder({ start, onClose, onPick }: { start: string; onClose: () => void; onPick: Pick }) {
  const [query, setQuery] = useState(start);
  const [library, setLibrary] = useState<LibraryResponse | null>(null);
  const [error, setError] = useState("");
  const [active, setActive] = useState(0);
  const list = useRef<HTMLUListElement>(null);

  useEffect(() => {
    api.library().then(setLibrary, (failure) => setError(errorMessage(failure)));
  }, []);

  const found = useMemo(() => findSongs(library?.charts ?? [], query), [library, query]);
  const index = Math.min(active, found.length - 1);

  useEffect(() => {
    list.current?.children[index]?.scrollIntoView?.({ block: "nearest" });
  }, [index, found]);

  const pick = (chart: LibraryChart, edit: boolean) => {
    onClose();
    onPick(chart.path, edit, library!);
  };

  /** Where the song is, to tell two of one title apart. */
  const place = (chart: LibraryChart) => {
    const books = library!.compilations.filter((book) => book.copies.includes(chart.path));
    if (books.length) return `Copy for ${books.map((book) => book.name).join(", ")}`;
    return library!.folders.find((folder) => folder.path === chart.folder && chart.folder)?.name;
  };

  const onKey = (event: KeyboardEvent) => {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      if (found.length) setActive((index + step + found.length) % found.length);
    } else if (event.key === "Enter" && !event.ctrlKey && !event.metaKey) {
      event.preventDefault();
      if (found[index]) pick(found[index], event.shiftKey);
    }
  };

  return (
    <Modal title="Find a song" onClose={onClose} testId="quick-switcher" initialFocus="input">
      <div className="quick-switcher">
        <input
          type="text"
          role="combobox"
          aria-label="Find a song by title, artist or key"
          aria-expanded="true"
          aria-controls="quick-switcher-list"
          aria-autocomplete="list"
          aria-activedescendant={found[index] ? `quick-switcher-${index}` : undefined}
          placeholder="Title, artist or key"
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          enterKeyHint="go"
          value={query}
          onChange={(event) => {
            setQuery(event.target.value);
            setActive(0);
          }}
          onKeyDown={onKey}
        />
        <ul ref={list} id="quick-switcher-list" role="listbox" aria-label="Songs">
          {found.map((chart, row) => (
            <li
              key={chart.path}
              id={`quick-switcher-${row}`}
              role="option"
              aria-selected={row === index}
              className="viewer-row"
              // Focus stays in the box.
              onMouseDown={(event) => event.preventDefault()}
              onMouseMove={() => setActive(row)}
              onClick={(event) => pick(chart, event.shiftKey)}
            >
              <span className="viewer-row-text">
                <span className="viewer-row-title">{songTitle(chart)}</span>
                <span className="viewer-row-artist">
                  {[chart.artist, place(chart)].filter(Boolean).join(" · ")}
                </span>
              </span>
              <span className="viewer-row-key">{prettyKey(chart.key)}</span>
            </li>
          ))}
        </ul>
        {!found.length &&
          (error ? (
            <p className="viewer-none" role="alert">Could not load the library: {error}</p>
          ) : !library ? (
            <LibraryLoading />
          ) : (
            <p className="viewer-none" role="status">
              {library.charts.length ? `No song matches “${query.trim()}”.` : "Your library is empty."}
            </p>
          ))}
        <p className="quick-switcher-hint muted small">
          <kbd>Enter</kbd> open the sheet · <kbd>Shift</kbd>+<kbd>Enter</kbd> edit
        </p>
      </div>
    </Modal>
  );
}
