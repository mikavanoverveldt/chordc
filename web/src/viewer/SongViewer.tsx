/** A song as a sheet to read from: with the set in a side list that can be hidden. */
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type MouseEvent,
} from "react";
import { useEditor } from "../app/store";
import { errorMessage } from "../app/toasts";
import { ExportMenu } from "../components/ExportMenu";
import { FavouriteButton, setFavourites } from "../components/FavouriteButton";
import {
  AlertIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  FitPageIcon,
  FitWidthIcon,
  MinusIcon,
  PencilIcon,
  PlusIcon,
  PrintIcon,
} from "../components/icons";
import { SidebarButton } from "../components/SidebarButton";
import { useBackClose } from "../lib/backClose";
import { copyAsText } from "../lib/textExport";
import { downloadExport, toastExported, type ExportFormat } from "../lib/export";
import { usePlayTimer } from "../lib/recentlyPlayed";
import { isTouch, useTouch } from "../lib/touch";
import { attachPinch, type PinchHandlers, type Point } from "../preview/pinch";
import { usePedalNextSong } from "./pedalNextSong";
import { PitchPipe } from "./PitchPipe";
import { useChordShapes } from "./ChordShapes";
import { jumped } from "./HalfPageTurns";
import { printSheet, removePrintSheet } from "./printSheet";
import { SectionChips } from "./SectionChips";
import { SheetPage, usePdf } from "./SheetPage";
import { prettyKey, SongList, songTitle } from "./SongList";
import { SPREAD_GAP, spreadWidth, twoPageItem } from "./twoPageSpread";
import type { SongSet } from "./types";
import { UpNext } from "./UpNext";
import { useReadingGestures, useWakeLock } from "./touchReading";
import { useSong } from "./useSong";
import { ViewButton } from "./ViewButton";
import { viewItems } from "./viewMenu";
import { OPEN_OVERLAY, runViewShortcut, useViewOption, type ViewContext } from "./viewOptions";

export type SongViewerProps = {
  path: string;
  set: SongSet;
  shift: number;
  /** Every song's shift, for the Up next line and to ready the neighbours in their own key. */
  shifts?: Record<string, number>;
  onShift: (next: number) => void;
  onSelect: (path: string) => void;
  onBack: () => void;
  onEdit: () => void;
};

const LIST_HIDDEN_KEY = "chordc.viewer.listHidden";
const NARROW = "(max-width: 719.98px)";
/** A phone held sideways: too low to give the list a column. */
const SHORT = "(max-height: 499.98px)";
/** The widest a page gets when fitted to width, with the list hidden. */
const WIDE_MAX = 820;
/** Room each side of the page needs before the neighbouring songs sit there. */
const SIDE_ROOM = 184;
/** The desk's side padding, as in viewer.css. */
const DESK_PAD = 16;

function useMedia(media: string) {
  return useSyncExternalStore(
    (changed) => {
      const query = window.matchMedia(media);
      query.addEventListener("change", changed);
      return () => query.removeEventListener("change", changed);
    },
    () => window.matchMedia(media).matches,
  );
}

const storedHidden = () => {
  try {
    return window.localStorage.getItem(LIST_HIDDEN_KEY) === "1";
  } catch {
    return false;
  }
};

/** A mouse click leaves the keyboard on the sheet, so Space and arrows keep paging. */
function keepFocusOffButtons(event: MouseEvent) {
  if (!(event.target as HTMLElement).closest("button")) return;
  event.preventDefault();
  (document.activeElement as HTMLElement | null)?.blur();
}

export function SongViewer(props: SongViewerProps) {
  const { path, set, shift, onShift, onSelect, onBack, onEdit } = props;
  const { toast, tree } = useEditor();
  const index = set.charts.findIndex((chart) => chart.path === path);
  const chart = set.charts[index];
  const previous = set.charts[index - 1];
  const next = set.charts[index + 1];
  const around = [next, previous].flatMap((other) => (other ? [other.path] : []));
  const song = useSong(path, shift, viewItems, { around, shifts: props.shifts });
  usePlayTimer(tree?.folder, path, song.status === "ready");
  const narrow = useMedia(NARROW);
  const short = useMedia(SHORT);
  const touch = useTouch();
  /** Phones: the list lies over the sheet for as long as it takes to pick from it. */
  const compact = touch && (narrow || short);
  const [overlay, setOverlay] = useState(false);
  const listOpen = compact && overlay;
  useBackClose(listOpen, () => setOverlay(false));
  useWakeLock(touch);
  const [wantsHidden, setWantsHidden] = useState(storedHidden);
  const listHidden = compact || narrow || wantsHidden;
  const root = useRef<HTMLDivElement>(null);
  const refocus = useRef(false);
  const [zoom, setZoom] = useState<number | null>(null);
  const [desk, setDesk] = useState({ width: 0, height: 0 });
  const [page, setPage] = useState(1);
  const [printing, setPrinting] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const position = useRef(0);
  /** A point on a page that stays under the finger through a zoom. */
  const anchor = useRef<{ page: number; u: number; v: number; x: number; y: number } | null>(null);

  // The previous sheet stays up until the next song's is ready.
  const held = useRef<{ pdf: ArrayBuffer; width: number; height: number } | null>(null);
  if (song.pdf && song.compile) {
    held.current = {
      pdf: song.pdf,
      width: song.compile.pageSize.width || 612,
      height: song.compile.pageSize.height || 792,
    };
  }
  if (song.status === "error") held.current = null;
  const { doc, from, error: drawError } = usePdf(held.current?.pdf ?? null);
  // The chips change together with the pages they point into.
  const sections = useRef(song.compile?.sections);
  if (!doc) sections.current = undefined;
  else if (from === song.pdf) sections.current = song.compile?.sections;
  const error = song.error ?? drawError;
  const natural = held.current ?? { width: 612, height: 792 };

  // Stars changed here; the set is only brought up to date on a change of song.
  const [starred, setStarred] = useState<Record<string, boolean>>({});
  useEffect(() => setStarred({}), [set]);
  const star = async (on: boolean) => {
    setStarred((all) => ({ ...all, [path]: on }));
    try {
      await setFavourites([path], on);
    } catch (failure) {
      setStarred((all) => ({ ...all, [path]: !on }));
      toast("Could not change favourites: " + errorMessage(failure), "error");
    }
  };

  const pageCount = doc?.numPages ?? 0;
  const [twoPages] = useViewOption(twoPageItem.id, false);
  const paired = twoPages ? spreadWidth(desk, natural, pageCount) : null;
  const spread = paired !== null;
  const fit =
    paired ??
    (listHidden
      ? Math.min(WIDE_MAX, desk.width)
      : Math.min(desk.width, (desk.height * natural.width) / natural.height));
  const pageWidth = Math.max(160, Math.floor(zoom === null ? fit : natural.width * zoom));
  const pageHeight = Math.round((pageWidth * natural.height) / natural.width);
  const scale = pageWidth / natural.width;
  const sheetWidth = spread ? 2 * pageWidth + SPREAD_GAP : pageWidth;
  const sides = listHidden && (desk.width - sheetWidth) / 2 + (touch ? 4 : DESK_PAD) >= SIDE_ROOM;

  // Only over a drawn page that these positions were measured on.
  const chords = useChordShapes(
    song.pdf && from === song.pdf ? song.compile?.chords : undefined,
    natural,
    `${path} ${pageWidth}`,
  );

  const nns = Boolean(song.compileOptions.nns);
  const nnsTitle = nns ? "Nashville numbers do not change with the key" : undefined;
  const shownKey = song.key || (shift ? "" : chart?.key ?? "");
  const signed = shift > 0 ? `+${shift}` : `−${-shift}`;
  const printable = song.current && !!doc && from === song.pdf && !drawError;
  const view: ViewContext = { ...props, song, scroller, toast };
  const shownItems = viewItems.filter((item) => !item.when || item.when(view));

  useEffect(() => {
    const node = scroller.current;
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (width > 0) setDesk({ width, height });
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  useEffect(() => removePrintSheet, []);

  useLayoutEffect(() => {
    position.current = 0;
    anchor.current = null;
    setPage(1);
    setOverlay(false);
    // On a phone each song starts fitted; zoomed in, it would open off to the side.
    if (isTouch()) setZoom(null);
    if (scroller.current) scroller.current.scrollTop = 0;
  }, [path]);

  // Zooming, or showing and hiding the list, keeps the same part of the song in view.
  useLayoutEffect(() => {
    const node = scroller.current;
    if (!node) return;
    node.querySelector<HTMLElement>(".viewer-pages")?.style.removeProperty("transform");
    const held = anchor.current;
    anchor.current = null;
    const page = held && node.querySelectorAll(".sheet-page")[held.page];
    if (page) {
      const box = page.getBoundingClientRect();
      node.scrollLeft += box.left + held.u * box.width - held.x;
      node.scrollTop += box.top + held.v * box.height - held.y;
    } else node.scrollTop = position.current * node.scrollHeight;
  }, [pageHeight]);

  // Going into or out of pairs keeps the page being read, at the top of its row.
  useLayoutEffect(() => {
    goToPage(spread ? page - ((page - 1) % 2) : page);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [spread]);

  /** Where each page starts, as a scroll position. */
  const pageTops = () => {
    const pages = Array.from(scroller.current?.querySelectorAll<HTMLElement>(".sheet-page") ?? []);
    return pages.map((node) => node.offsetTop - pages[0].offsetTop);
  };

  const onScroll = () => {
    const node = scroller.current;
    if (!node) return;
    position.current = node.scrollTop / (node.scrollHeight || 1);
    const atEnd = node.scrollTop > 0 && node.scrollTop + node.clientHeight >= node.scrollHeight - 2;
    const seen = pageTops().filter((top) => top <= node.scrollTop + node.clientHeight / 3).length;
    const number = atEnd ? pageCount : Math.max(1, seen);
    // A pair goes by its left page.
    setPage(spread ? number - ((number - 1) % 2) : number);
  };

  const goToPage = (number: number) => {
    const top = pageTops()[number - 1];
    if (top === undefined || !scroller.current) return;
    jumped();
    scroller.current.scrollTop = top;
    setPage(number);
  };

  // To the next page top if that is already in sight, else most of a screen.
  const turn = (direction: 1 | -1) => {
    const node = scroller.current;
    if (!node) return;
    const from = node.scrollTop;
    const height = node.clientHeight;
    const tops = pageTops();
    const edge =
      direction > 0 ? tops.find((top) => top > from + 4) : tops.filter((top) => top < from - 4).pop();
    node.scrollTop =
      edge !== undefined && Math.abs(edge - from) <= height ? edge : from + direction * height * 0.85;
  };

  const pedal = usePedalNextSong({
    path,
    previous,
    next,
    ready: !!song.error || (!!song.pdf && (!!drawError || from === song.pdf)),
    scroller,
    onSelect,
  });

  const toggleList = useCallback(() => {
    if (compact) {
      setOverlay((value) => !value);
      return;
    }
    if (narrow) return;
    setZoom(null);
    setWantsHidden((value) => {
      try {
        window.localStorage.setItem(LIST_HIDDEN_KEY, value ? "0" : "1");
      } catch {
        /* private mode: remembered for this visit only */
      }
      return !value;
    });
  }, [compact, narrow]);

  // The button moves between the list and the bar; a keyboard user stays on it.
  useLayoutEffect(() => {
    if (refocus.current) root.current?.querySelector<HTMLElement>(".sidebar-toggle")?.focus();
    refocus.current = false;
  }, [listHidden]);

  const sidebarButton = (compact || !narrow) && (
    <SidebarButton
      open={compact ? overlay : !listHidden}
      what="song list"
      onClick={(event) => {
        refocus.current = document.activeElement === event.currentTarget;
        toggleList();
      }}
    />
  );

  const stepZoom = (delta: number) =>
    setZoom(Math.min(3, Math.max(0.25, Number((scale + delta).toFixed(2)))));

  /** The spot on a page under the screen point x, y. */
  const spotAt = (x: number, y: number) => {
    const pages = Array.from(scroller.current?.querySelectorAll(".sheet-page") ?? []);
    const index = pages.findIndex((node) => node.getBoundingClientRect().bottom >= y);
    const page = index < 0 ? pages.length - 1 : index;
    const box = pages[page]?.getBoundingClientRect();
    return box ? { page, u: (x - box.left) / box.width, v: (y - box.top) / box.height } : null;
  };

  /** Zooms to `target` (null fits), putting `spot` at x, y. False if the size stays the same. */
  const zoomAt = (target: number | null, spot: ReturnType<typeof spotAt>, x: number, y: number) => {
    const width = Math.max(160, Math.floor(target === null ? fit : natural.width * target));
    if (spot && width !== pageWidth) anchor.current = { ...spot, x, y };
    setZoom(target);
    return width !== pageWidth;
  };

  /** Pinching stretches the drawn pages; lifting the fingers redraws them at that size. */
  const pinch = useRef<PinchHandlers>({ move: () => {}, commit: () => {} });
  const pinched = useRef<{ spot: ReturnType<typeof spotAt>; from: Point } | null>(null);
  const pagesBox = () => scroller.current?.querySelector<HTMLElement>(".viewer-pages");
  const bounds = { min: fit / natural.width, max: Math.max(3, fit / natural.width) };
  const clampScale = (factor: number) => Math.min(bounds.max, Math.max(bounds.min, scale * factor));
  pinch.current = {
    start: (centre) => {
      const node = scroller.current!;
      const pages = pagesBox();
      if (!pages) return;
      const box = node.getBoundingClientRect();
      pinched.current = { spot: spotAt(box.left + centre.x, box.top + centre.y), from: centre };
      pages.style.transformOrigin = `${centre.x + node.scrollLeft - pages.offsetLeft}px ${centre.y + node.scrollTop - pages.offsetTop}px`;
    },
    move: (factor, centre) => {
      const pages = pagesBox();
      const from = pinched.current?.from;
      if (!pages || !from) return;
      pages.style.transform = `translate(${centre.x - from.x}px, ${centre.y - from.y}px) scale(${clampScale(factor) / scale})`;
    },
    commit: (factor, centre) => {
      const held = pinched.current;
      pinched.current = null;
      if (!held) return;
      const target = clampScale(factor);
      const box = scroller.current!.getBoundingClientRect();
      const changed = zoomAt(target <= bounds.min * 1.02 ? null : target, held.spot, box.left + centre.x, box.top + centre.y);
      // Otherwise the layout effect drops the stretch, together with the new size.
      if (!changed) pagesBox()?.style.removeProperty("transform");
    },
  };

  useEffect(() => {
    if (!touch || !scroller.current) return;
    return attachPinch(scroller.current, {
      start: (centre) => pinch.current.start?.(centre),
      move: (factor, centre) => pinch.current.move(factor, centre),
      commit: (factor, centre) => pinch.current.commit(factor, centre),
    });
  }, [touch]);

  const gestures = useReadingGestures({
    onSwipe: (step) => {
      const other = step > 0 ? next : previous;
      if (other) onSelect(other.path);
    },
    onDoubleTap: (x, y) =>
      void zoomAt(zoom === null ? Math.min(bounds.max, scale * 2) : null, spotAt(x, y), x, y),
  });

  const print = async () => {
    if (!printable || !doc || printing) return;
    setPrinting(true);
    try {
      await printSheet(doc);
    } catch (failure) {
      toast("Could not print: " + errorMessage(failure), "error");
    }
    setPrinting(false);
  };

  const exportAs = async (format: ExportFormat) => {
    if (format === "chat") {
      const name = chart?.name ?? path;
      const copied = { source: song.source, name, compileOptions: song.compileOptions };
      return copyAsText([async () => copied], toast);
    }
    try {
      const { filename } = await downloadExport({
        format,
        source: song.source,
        name: chart?.name ?? path,
        compileOptions: song.compileOptions,
      });
      toastExported(toast, `Exported ${filename}`);
    } catch (failure) {
      toast("Export failed: " + errorMessage(failure), "error");
    }
  };

  const onKey = (event: KeyboardEvent) => {
    const target = event.target as HTMLElement;
    if (event.defaultPrevented || event.altKey) return;
    const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
    if (document.querySelector(OPEN_OVERLAY)) {
      // The browser has its own Ctrl+B; keep it off here too.
      if ((event.ctrlKey || event.metaKey) && key === "b") event.preventDefault();
      return;
    }
    // Print and the song list work from the page box and the song search too.
    if (event.ctrlKey || event.metaKey) {
      if (key === "p") {
        event.preventDefault();
        void print();
      } else if (key === "b") {
        event.preventDefault();
        toggleList();
      }
      return;
    }
    if (target.closest?.("input, textarea, select, [contenteditable='true']")) return;
    // Space on a button reached by keyboard presses that button.
    if (key === " " && target.closest?.("button")) return;
    if (["PageDown", "ArrowRight", "ArrowDown"].includes(key) || (key === " " && !event.shiftKey)) {
      if (!pedal.press(1, event.repeat)) turn(1);
    } else if (["PageUp", "ArrowLeft", "ArrowUp", " "].includes(key)) {
      if (!pedal.press(-1, event.repeat)) turn(-1);
    } else if (key === "+" || key === "=") stepZoom(0.15);
    else if (key === "-") stepZoom(-0.15);
    else if (key === "0") setZoom(null);
    else if (event.repeat || !runViewShortcut(shownItems, key, view)) return;
    event.preventDefault();
  };
  const keys = useRef(onKey);
  keys.current = onKey;
  useEffect(() => {
    const listen = (event: KeyboardEvent) => keys.current(event);
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);

  const neighbour = (other: typeof chart, word: "Previous" | "Next", className: string) => {
    const Icon = word === "Next" ? ChevronRightIcon : ChevronLeftIcon;
    if (!other) {
      // By finger the pair keeps its place, so at either end the button only greys out.
      return touch && className === "icon-button" ? (
        <button type="button" className={className} aria-label={`${word} song`} disabled>
          <Icon size={16} />
        </button>
      ) : null;
    }
    const label = `${word} song: ${songTitle(other)}`;
    return (
      <button
        type="button"
        className={className}
        aria-label={label}
        title={label}
        onClick={() => onSelect(other.path)}
      >
        <Icon size={className === "icon-button" ? 16 : 24} />
        {className !== "icon-button" && (
          <span className="viewer-side-text">
            <span>{word} song</span>
            <span>{songTitle(other)}</span>
          </span>
        )}
      </button>
    );
  };

  return (
    <div ref={root} className={`viewer ${listHidden ? "is-list-hidden" : ""}`} onMouseDown={keepFocusOffButtons}>
      {!listHidden && (
        <SongList set={set} path={path} onSelect={onSelect} onBack={onBack} toggle={sidebarButton} />
      )}
      {listOpen && (
        <div className="viewer-overlay">
          <SongList
            set={set}
            path={path}
            onSelect={(picked) => {
              setOverlay(false);
              if (picked !== path) onSelect(picked);
            }}
            onBack={onBack}
            toggle={sidebarButton}
          />
        </div>
      )}
      <main className="viewer-main">
        <header className="viewer-bar">
          {listHidden && (
            /* Laid out as the editor's brand and button, so neither moves. */
            <div className="viewer-nav">
              <button
                type="button"
                className="brand brand-button"
                aria-label="Back to library"
                title="Back to library"
                onClick={onBack}
              >
                <span className="brand-word">chordc</span>
                {touch && (
                  <svg className="brand-home" viewBox="0 0 16 16" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" aria-hidden="true">
                    <path d="M2 7.5 8 2.5l6 5M3.5 6.5v7h3.5v-4h2v4h3.5v-7" />
                  </svg>
                )}
              </button>
              {sidebarButton}
            </div>
          )}
          <div className="viewer-lead">
            <h1>{chart ? songTitle(chart) : path}</h1>
            <span className="viewer-artist">{chart?.artist}</span>
            {listHidden && !sides && set.charts.length > 1 && (
              <span className="viewer-steps">
                {neighbour(previous, "Previous", "icon-button")}
                {neighbour(next, "Next", "icon-button")}
              </span>
            )}
          </div>

          <div className="viewer-key" role="group" aria-label="Key" title={nnsTitle}>
            <button
              type="button"
              className="icon-button"
              aria-label="Key down a semitone"
              title={nnsTitle ?? "Key down a semitone"}
              disabled={nns}
              onClick={() => onShift(shift - 1)}
            >
              <MinusIcon />
            </button>
            <span className="viewer-key-value" aria-live="polite">
              <PitchPipe key={path} metadata={song.compile?.metadata} shownKey={shownKey}>
                {shownKey ? (
                  <>
                    <span className="viewer-key-word">Key</span> <strong>{prettyKey(shownKey)}</strong>
                  </>
                ) : (
                  <strong>{shift ? signed : <span className="viewer-key-none">Key</span>}</strong>
                )}
              </PitchPipe>
            </span>
            <button
              type="button"
              className="icon-button"
              aria-label="Key up a semitone"
              title={nnsTitle ?? "Key up a semitone"}
              disabled={nns}
              onClick={() => onShift(shift + 1)}
            >
              <PlusIcon />
            </button>
            {shift !== 0 && !nns && (
              <>
                {shownKey && <span className="viewer-shift">{signed}</span>}
                <button type="button" className="button viewer-reset" onClick={() => onShift(0)}>
                  Reset
                </button>
              </>
            )}
          </div>

          {pageCount > 1 && (
            <label className="viewer-pagebox">
              <input
                type="number"
                min={1}
                max={pageCount}
                value={Math.min(page, pageCount)}
                aria-label="Page number"
                onChange={(event) => goToPage(Number(event.target.value))}
              />
              of {pageCount}
            </label>
          )}

          <div className="viewer-zoom" role="group" aria-label="Zoom">
            <button type="button" className="icon-button" aria-label="Zoom out" title="Zoom out (-)" onClick={() => stepZoom(-0.15)}>
              <MinusIcon />
            </button>
            <button type="button" className="zoom-label viewer-percent" title="Fit (0)" onClick={() => setZoom(null)}>
              {Math.round(scale * 100)}%
            </button>
            <button type="button" className="icon-button" aria-label="Zoom in" title="Zoom in (+)" onClick={() => stepZoom(0.15)}>
              <PlusIcon />
            </button>
            <button
              type="button"
              className="icon-button"
              aria-label={listHidden && !spread ? "Fit width" : "Fit page"}
              title={listHidden && !spread ? "Fit width (0)" : "Fit page (0)"}
              aria-pressed={zoom === null}
              onClick={() => setZoom(null)}
            >
              {listHidden && !spread ? <FitWidthIcon /> : <FitPageIcon />}
            </button>
          </div>

          <div className="viewer-actions">
            <ViewButton items={shownItems} view={view} />
            {chart && (
              <FavouriteButton
                className="icon-button"
                title={songTitle(chart)}
                on={starred[path] ?? !!chart.favourite}
                onToggle={(on) => void star(on)}
              />
            )}
            <button
              type="button"
              className="button viewer-print"
              aria-label="Print"
              title="Print (Ctrl+P)"
              disabled={!printable}
              aria-busy={printing}
              onClick={() => void print()}
            >
              <PrintIcon />
              <span className="button-label">Print</span>
            </button>
            <ExportMenu
              disabled={!song.current}
              disabledTitle="There is no sheet to export yet"
              onExport={(format) => void exportAs(format)}
            />
            <button type="button" className="button viewer-edit" aria-label="Edit" title="Edit this song" onClick={onEdit}>
              <PencilIcon />
              <span className="button-label">Edit</span>
            </button>
          </div>
        </header>

        {!error && <SectionChips sections={sections.current} scroller={scroller} scale={scale} />}

        <div className="viewer-desk">
          <div
            ref={scroller}
            className="viewer-scroll"
            tabIndex={0}
            role="region"
            aria-label="Sheet"
            onScroll={onScroll}
            {...(touch ? gestures : undefined)}
          >
            {error ? (
              <div className="viewer-problem" role="alert">
                <AlertIcon size={24} />
                <h2>This song can’t be shown as a sheet</h2>
                <p>{error}</p>
                <button type="button" className="button" onClick={onEdit}>
                  <PencilIcon />
                  Edit
                </button>
              </div>
            ) : (
              <div
                className={`viewer-pages ${spread ? "is-spread" : ""} ${song.pdf ? "" : "is-waiting"}`}
                // Fitted, each pair gets a screenful, so a turn shows the next two and nothing else.
                style={
                  spread
                    ? { gap: SPREAD_GAP, gridAutoRows: zoom === null ? `minmax(${desk.height}px, max-content)` : undefined }
                    : undefined
                }
              >
                {doc ? (
                  Array.from({ length: pageCount }, (_, number) => (
                    <SheetPage key={number} doc={doc} pageNumber={number + 1} width={pageWidth} height={pageHeight}>
                      {chords.spots(number)}
                    </SheetPage>
                  ))
                ) : (
                  <>
                    <span className="sr-only" role="status">Loading the sheet…</span>
                    {desk.width > 0 && (
                      <div className="preview-page preview-skeleton" style={{ width: pageWidth, height: pageHeight }} aria-hidden="true">
                        <span /><span /><span /><span /><span />
                      </div>
                    )}
                  </>
                )}
              </div>
            )}
          </div>
          <div className="viewer-turned" aria-live="polite">
            {pedal.hint && <span>{pedal.hint}</span>}
          </div>
          {sides && neighbour(previous, "Previous", "viewer-side is-previous")}
          {sides && neighbour(next, "Next", "viewer-side is-next")}
          {shownItems.map(({ id, Part }) => Part && <Part key={id} {...view} />)}
          {chords.popover}
        </div>
        <UpNext set={set} path={path} shifts={props.shifts} ready={song.current} load={song.load} onSelect={onSelect} />
      </main>
    </div>
  );
}
