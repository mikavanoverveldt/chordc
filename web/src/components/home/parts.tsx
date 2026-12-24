import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { LIBRARY_PROGRESS_EVENT } from "../../api/client";
import type { SortField, SortState } from "../../lib/libraryOps";
import { playedAgo, type Played } from "../../lib/recentlyPlayed";
import { ChevronDownIcon, PencilIcon } from "../icons";

export function relativeTime(seconds: number): string {
  if (!seconds) return "unknown";
  const delta = Math.max(0, Date.now() / 1000 - seconds);
  if (delta < 90) return "just now";
  if (delta < 3600) return `${Math.round(delta / 60)} min ago`;
  if (delta < 7200) return "1 hour ago";
  if (delta < 86400) return `${Math.round(delta / 3600)} hours ago`;
  if (delta < 172800) return "Yesterday";
  if (delta < 7 * 86400) return `${Math.round(delta / 86400)} days ago`;
  return new Date(seconds * 1000).toLocaleDateString();
}

export function PlayedCell({ played }: { played?: Played[string] }) {
  return (
    <span role="cell" className="home-col-played">
      {!played ? (
        "Never"
      ) : (
        <>
          <span>{playedAgo(played.at)}</span>
          <span className="home-played-count" aria-hidden="true">{played.count}×</span>
          <span className="sr-only">, {played.count === 1 ? "once" : `${played.count} times`}</span>
        </>
      )}
    </span>
  );
}

const LONG_PRESS_MS = 500;

/**
 * Touch long-press handlers. Holding still runs `run` once; the click and the
 * native context menu (Android) that would follow are swallowed.
 */
export function useLongPress() {
  const press = useRef({ timer: 0, x: 0, y: 0, run: null as (() => void) | null });
  const cancel = useCallback(function stop() {
    window.clearTimeout(press.current.timer);
    press.current.run = null;
    document.removeEventListener("scroll", stop, true);
  }, []);
  useEffect(() => cancel, [cancel]);

  const fire = () => {
    const run = press.current.run;
    if (!run) return;
    cancel();
    const swallow = (event: Event) => {
      event.preventDefault();
      event.stopPropagation();
    };
    document.addEventListener("click", swallow, { capture: true, once: true });
    // A new touch is a new gesture, whether or not a click followed this one.
    document.addEventListener(
      "pointerdown",
      () => document.removeEventListener("click", swallow, true),
      { capture: true, once: true },
    );
    run();
  };

  return (run: (element: HTMLElement) => void) => ({
    onPointerDown: (event: React.PointerEvent<HTMLElement>) => {
      cancel();
      if (event.isPrimary === false) return; // a second finger
      const element = event.currentTarget;
      press.current = {
        x: event.clientX,
        y: event.clientY,
        run: () => run(element),
        timer: window.setTimeout(fire, LONG_PRESS_MS),
      };
      document.addEventListener("scroll", cancel, true);
    },
    onPointerMove: (event: React.PointerEvent) => {
      if (Math.hypot(event.clientX - press.current.x, event.clientY - press.current.y) > 10) cancel();
    },
    onPointerUp: cancel,
    onPointerCancel: cancel,
    onContextMenuCapture: (event: React.MouseEvent) => {
      event.preventDefault();
      event.stopPropagation();
      fire();
    },
  });
}

/** A key with real flat and sharp signs: B♭m rather than Bbm. */
export function KeySymbol({ value }: { value: string }) {
  return <>{value.replace(/^([A-H])b/, "$1♭").replace(/^([A-H])#/, "$1♯")}</>;
}

/** A row's way into the editor, shown on hover or keyboard focus. */
export function RowEdit({ title, onEdit }: { title: string; onEdit: () => void }) {
  return (
    <button
      type="button"
      className="home-edit"
      aria-label={`Edit ${title}`}
      title="Open in the editor"
      // Its clicks, keys and drags are not the row's.
      draggable
      onDragStart={(event) => {
        event.preventDefault();
        event.stopPropagation();
      }}
      onClick={(event) => {
        event.stopPropagation();
        onEdit();
      }}
      onDoubleClick={(event) => event.stopPropagation()}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") event.stopPropagation();
      }}
    >
      <PencilIcon size={14} /> Edit
    </button>
  );
}

export function EmptyState({
  title,
  children,
  actions,
  testId,
}: {
  title: string;
  children: ReactNode;
  actions: ReactNode;
  testId?: string;
}) {
  return (
    <div className="home-state home-empty" role="status" data-testid={testId}>
      <strong>{title}</strong>
      {children}
      <span className="home-empty-actions">{actions}</span>
    </div>
  );
}

export function SortHeader({
  field,
  label,
  className,
  sort,
  onSort,
}: {
  field: SortField;
  label: string;
  className?: string;
  sort: SortState;
  onSort: (field: SortField) => void;
}) {
  const active = sort.field === field;
  return (
    <span
      role="columnheader"
      className={className}
      aria-sort={!active ? "none" : sort.direction === "asc" ? "ascending" : "descending"}
    >
      <button
        type="button"
        className={`home-sort-button ${active ? "is-active" : ""}`}
        onClick={() => onSort(field)}
      >
        {label}
        {active && (
          <ChevronDownIcon
            size={12}
            className={`home-sort-arrow ${sort.direction === "asc" ? "is-asc" : ""}`}
          />
        )}
      </button>
    </span>
  );
}

/** "Loading 12 of 40 charts…" while the browser build downloads them, else "". */
export function useLibraryProgress() {
  const [text, setText] = useState("");
  useEffect(() => {
    const show = (event: Event) => setText((event as CustomEvent<string>).detail);
    window.addEventListener(LIBRARY_PROGRESS_EVENT, show);
    return () => window.removeEventListener(LIBRARY_PROGRESS_EVENT, show);
  }, []);
  return text;
}

export function LibraryLoading() {
  const progress = useLibraryProgress();
  return <div className="home-state" role="status">{progress || "Loading library…"}</div>;
}
