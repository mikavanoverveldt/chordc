/** The set the song was opened from: search it, pick from it. */
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { BookIcon, ChevronLeftIcon, FolderIcon, SearchIcon } from "../components/icons";
import { openQuickSwitcher } from "../lib/quickSwitcher";
import { foldText } from "../lib/utils";
import type { SongSet } from "./types";

/** A key as musicians write it: B♭, F♯m. */
export const prettyKey = (key: string) =>
  key.replace(/^([A-H])b/, "$1♭").replace(/^([A-H])#/, "$1♯");

export const songTitle = (chart: { title: string; name: string }) =>
  chart.title || chart.name.replace(/\.txt$/i, "");

export function SongList({
  set,
  path,
  onSelect,
  onBack,
  toggle,
}: {
  set: SongSet;
  path: string;
  onSelect: (path: string) => void;
  onBack: () => void;
  toggle: ReactNode;
}) {
  const [query, setQuery] = useState("");
  const list = useRef<HTMLUListElement>(null);
  const needle = foldText(query.trim());
  const charts = needle
    ? set.charts.filter((chart) =>
        [songTitle(chart), chart.artist, chart.key, prettyKey(chart.key), ...(chart.tags ?? [])].some((text) =>
          foldText(text).includes(needle),
        ),
      )
    : set.charts;
  // One row is in the tab order: the current song, else the first match.
  const tabbable = charts.some((chart) => chart.path === path) ? path : charts[0]?.path;

  useEffect(() => {
    list.current?.querySelector('[aria-current="true"]')?.scrollIntoView({ block: "nearest" });
  }, [path]);

  const pick = (index: number) => {
    const chart = charts[Math.max(0, Math.min(charts.length - 1, index))];
    if (!chart) return;
    list.current?.querySelectorAll("button")[charts.indexOf(chart)]?.focus();
    onSelect(chart.path);
  };

  /** The dividers before the song `before` (null: the end); not while searching. */
  const breaks = (before: string | null) =>
    (needle ? [] : (set.breaks ?? [])).flatMap((item, index) =>
      item.before === before ? (
        <li key={`break-${index}`} className="viewer-break">{item.name}</li>
      ) : [],
    );

  const onRowKey = (event: KeyboardEvent, index: number) => {
    const next = { ArrowDown: index + 1, ArrowUp: index - 1, Home: 0, End: charts.length - 1 }[
      event.key
    ];
    if (next === undefined) return;
    event.preventDefault();
    pick(next);
  };

  return (
    <aside className="viewer-list" aria-label="Songs">
      <div className="viewer-list-head">
        <button type="button" className="button viewer-library" onClick={onBack}>
          <ChevronLeftIcon />
          Library
        </button>
        {toggle}
      </div>
      <label className="viewer-search">
        <SearchIcon />
        <span className="sr-only">Search songs by title, artist or key</span>
        <input
          type="search"
          placeholder="Search songs"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              setQuery("");
              event.currentTarget.blur();
            } else if (event.key === "Enter" || event.key === "ArrowDown") {
              event.preventDefault();
              pick(0);
            }
          }}
        />
      </label>
      <h2 className="viewer-set">
        {set.compilation ? <BookIcon /> : <FolderIcon />}
        <span className="viewer-set-name">{set.label}</span>
        <span className="viewer-set-count">{set.charts.length}</span>
      </h2>
      <ul ref={list} className="viewer-rows">
        {charts.flatMap((chart, index) => [
          ...breaks(chart.path),
          <li key={chart.path}>
            <button
              type="button"
              className="viewer-row"
              aria-current={chart.path === path ? "true" : undefined}
              tabIndex={chart.path === tabbable ? 0 : -1}
              onClick={() => onSelect(chart.path)}
              onKeyDown={(event) => onRowKey(event, index)}
            >
              {set.compilation && (
                <span className="viewer-row-number">
                  {(set.order?.indexOf(chart.path) ?? set.charts.indexOf(chart)) + 1}
                </span>
              )}
              <span className="viewer-row-text">
                <span className="viewer-row-title">{songTitle(chart)}</span>
                <span className="viewer-row-artist">{chart.artist}</span>
              </span>
              <span className="viewer-row-key">{prettyKey(chart.key)}</span>
            </button>
          </li>,
        ]).concat(breaks(null))}
      </ul>
      {!charts.length && (
        <p className="viewer-none" role="status">
          No song here matches “{query.trim()}”.
        </p>
      )}
      <button
        type="button"
        className="button viewer-everywhere"
        title="Find a song (Ctrl+K)"
        onClick={() => {
          openQuickSwitcher(query);
          setQuery("");
        }}
      >
        <SearchIcon />
        Search whole library
      </button>
    </aside>
  );
}
