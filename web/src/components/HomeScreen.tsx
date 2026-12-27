import { Fragment, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { api, LIBRARY_CHANGED_EVENT } from "../api/client";
import type { Compilation, LibraryChart, LibraryResponse } from "../api/types";
import { useEditor } from "../app/store";
import { downloadBlob, fileStem, uniqueName } from "../lib/utils";
import { useTouch } from "../lib/touch";
import {
  downloadExport,
  exportToFile,
  shareExports,
  toastExported,
  type ExportFormat,
} from "../lib/export";
import { useBackClose } from "../lib/backClose";
import { setSummary } from "../lib/duration";
import { localPlace } from "../lib/host";
import { readPlayed } from "../lib/recentlyPlayed";
import {
  deleteLibraryFiles,
  duplicateLibraryFiles,
  moveLibraryFiles,
  sectionLabel,
  visibleCharts,
  type LibrarySection,
  type SortField,
  type SortState,
} from "../lib/libraryOps";
import { printSetList } from "../lib/setlist";
import {
  hasLibraryDrag,
  readLibraryDrag,
  setLibraryDragImage,
  writeLibraryDrag,
} from "../lib/drag";
import { allTags, hasTag, rememberTags } from "../lib/tags";
import { ContextMenu, type ContextMenuItem } from "./ContextMenu";
import { TagChips } from "./home/TagChips";
import { TagsDialog } from "./TagsDialog";
import { SelectionMenu } from "./home/SelectionMenu";
import { useSetOrder } from "./home/setOrder";
import { useSetBreaks } from "./home/useSetBreaks";
import { SongLength } from "./home/SongLength";
import { FoundIn, ProgressionEmpty, useProgressionSearch } from "./home/progressionSearch";
import { ExportMenu } from "./ExportMenu";
import { copyAsText } from "../lib/textExport";
import { SetBookDialog } from "./SetBookDialog";
import { FavouriteButton, setFavourites } from "./FavouriteButton";
import { FolderButton } from "./FolderButton";
import { LibraryDeleteDialog } from "./LibraryDeleteDialog";
import { LibraryRenameDialog } from "./LibraryRenameDialog";
import { LyricMatch } from "./home/LyricMatch";
import { MissingKeysDialog } from "./MissingKeysDialog";
import {
  AlertIcon,
  BookIcon,
  ClockIcon,
  CloseIcon,
  FolderIcon,
  FolderOpenIcon,
  FolderPlusIcon,
  LibraryIcon,
  LyricsIcon,
  PencilIcon,
  PlusIcon,
  RefreshIcon,
  SearchIcon,
  PageIcon,
  SettingsIcon,
  StarIcon,
  UploadIcon,
} from "./icons";
import type { SongSet } from "../viewer/types";
import {
  EmptyState,
  KeySymbol,
  LibraryLoading,
  PlayedCell,
  RowEdit,
  SortHeader,
  relativeTime,
  useLongPress,
} from "./home/parts";

const CHART_SUFFIXES = [".txt", ".text", ".chord", ".chart", ".crd", ".chords", ".sheet"];
const MAX_DROP_BYTES = 2 * 1024 * 1024;
/** On a phone the selection bar waits, so it cannot land under a double-tap. */
const DOUBLE_TAP_MS = 350;

/** Where the user was in the library, kept for the session so coming back lands there. */
const place = {
  query: "",
  keyFilter: "any",
  tagFilter: "",
  sort: { field: "edited", direction: "desc" } as SortState,
  /** Compilations are sorted apart from the rest, set order first. */
  bookSort: { field: "set", direction: "asc" } as SortState,
  section: { kind: "all" } as LibrarySection,
  selectedPaths: [] as string[],
  anchorPath: null as string | null,
  focusPath: null as string | null,
  scrollTop: 0,
  /** The `compilationsError` already shown. */
  warned: "",
};

/** The folder the library was last showing, "" for none: a new chart goes there. */
export const homeFolder = () => (place.section.kind === "folder" ? place.section.path : "");

/** Drag target key of a compilation; no folder path contains a NUL. */
const bookKey = (id: string) => `\0${id}`;
const counted = (count: number) => `${count} chart${count === 1 ? "" : "s"}`;

export function HomeScreen({
  onOpenEditor,
  onOpenChart,
  onEditInCompilation,
}: {
  onOpenEditor: () => void;
  onOpenChart: (path: string, set: SongSet) => void;
  onEditInCompilation: (path: string, set: SongSet) => void;
}) {
  const editor = useEditor();
  const [library, setLibrary] = useState<LibraryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState(place.query);
  const [keyFilter, setKeyFilter] = useState(place.keyFilter);
  const [tagFilter, setTagFilter] = useState(place.tagFilter);
  const [tagsOpen, setTagsOpen] = useState(false);
  const [sort, setSort] = useState(place.sort);
  const [bookSort, setBookSort] = useState(place.bookSort);
  const [section, setSection] = useState(place.section);
  const [selectedPaths, setSelectedPaths] = useState(place.selectedPaths);
  const [anchorPath, setAnchorPath] = useState(place.anchorPath);
  const [barMenu, setBarMenu] = useState<"move" | "add" | null>(null);
  const [bookMenu, setBookMenu] = useState<{ x: number; y: number; book: Compilation } | null>(null);
  const [folderMenu, setFolderMenu] = useState<{ x: number; y: number; path: string } | null>(null);
  const [setBook, setSetBook] = useState<{ book: Compilation; print: boolean } | null>(null);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [menu, setMenu] = useState<{ x: number; y: number; label: string } | null>(null);
  const [renameOpen, setRenameOpen] = useState(false);
  const [keysOpen, setKeysOpen] = useState(false);
  const [dragPaths, setDragPaths] = useState<string[]>([]);
  const [dropTarget, setDropTarget] = useState<string | null>(null);
  const [dropMessage, setDropMessage] = useState("");
  const [dragging, setDragging] = useState(false);
  // Rows that just appeared or are on their way out, so only those animate.
  const [added, setAdded] = useState<ReadonlySet<string>>(() => new Set());
  const [leaving, setLeaving] = useState<ReadonlySet<string>>(() => new Set());
  const known = useRef<Set<string> | null>(null);
  const addedTimer = useRef(0);
  const fileInput = useRef<HTMLInputElement | null>(null);
  const selectAllRef = useRef<HTMLInputElement | null>(null);
  const exportButtonRef = useRef<HTMLButtonElement | null>(null);
  const tableRef = useRef<HTMLDivElement | null>(null);
  const restored = useRef(false);
  // Phones and tablets: a tap opens, a long press selects, nothing is dragged.
  const touch = useTouch();
  const longPress = useLongPress();
  const sectionsRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    Object.assign(place, { query, keyFilter, tagFilter, sort, bookSort, section, selectedPaths, anchorPath });
  }, [query, keyFilter, tagFilter, sort, bookSort, section, selectedPaths, anchorPath]);

  const load = useCallback(async (showLoading = true) => {
    if (showLoading) setLoading(true);
    try {
      const data = await api.library();
      const before = known.current;
      known.current = new Set(data.charts.map((chart) => chart.path));
      if (before) {
        setAdded(new Set([...known.current].filter((path) => !before.has(path))));
        window.clearTimeout(addedTimer.current);
        addedTimer.current = window.setTimeout(() => setAdded(new Set()), 600);
      }
      setLeaving(new Set());
      setLibrary(data);
      setError(null);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      if (showLoading) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const reload = () => void load(false);
    window.addEventListener(LIBRARY_CHANGED_EVENT, reload);
    return () => window.removeEventListener(LIBRARY_CHANGED_EVENT, reload);
  }, [load]);

  const charts = useMemo(() => library?.charts ?? [], [library]);
  const books = useMemo(() => library?.compilations ?? [], [library]);
  const openBook =
    section.kind === "compilation" ? books.find((book) => book.id === section.id) : undefined;
  const { toast } = editor;
  // A copy has its original's title, so its row says which compilation it is for.
  const copyOf = useMemo(() => {
    const names = new Map<string, string>();
    for (const book of books) {
      if (book.id === openBook?.id) continue;
      for (const path of book.copies) {
        names.set(path, names.has(path) ? `${names.get(path)}, ${book.name}` : book.name);
      }
    }
    return names;
  }, [books, openBook?.id]);

  useEffect(() => {
    const problem = library?.compilationsError ?? "";
    if (problem && problem !== place.warned) toast(problem, "error");
    place.warned = problem;
  }, [library, toast]);
  // A column no chart fills is left out.
  const hasCapo = charts.some((chart) => chart.capo != null);
  const hasLength = charts.some((chart) => chart.seconds);
  // The whole set, whatever the search shows.
  const setTime = openBook && setSummary(charts.filter((chart) => openBook.charts.includes(chart.path)));
  const played = useMemo(() => readPlayed(library?.folder), [library]);
  const hasPlayed = charts.some((chart) => played[chart.path]);
  const selectedSet = useMemo(() => new Set(selectedPaths), [selectedPaths]);
  const selectedCharts = useMemo(
    () => charts.filter((chart) => selectedSet.has(chart.path)),
    [charts, selectedSet],
  );
  const selectedChart = selectedCharts.length === 1 ? selectedCharts[0] : null;

  const selecting = selectedCharts.length > 0;
  const [barReady, setBarReady] = useState(false);
  useEffect(() => {
    if (!selecting) return setBarReady(false);
    const narrow = window.matchMedia?.("(max-width: 720px)").matches;
    const timer = window.setTimeout(() => setBarReady(true), narrow && !touch ? DOUBLE_TAP_MS : 0);
    return () => window.clearTimeout(timer);
  }, [selecting, touch]);

  // The phone's sections are one scrolling row; keep the current one on screen.
  useEffect(() => {
    if (!touch) return;
    sectionsRef.current
      ?.querySelector('[aria-current="page"]')
      ?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [touch, section, library]);

  const keys = useMemo(
    () => Array.from(new Set(charts.map((chart) => chart.key).filter(Boolean))).sort(),
    [charts],
  );

  const tags = useMemo(() => allTags(charts), [charts]);
  useEffect(() => rememberTags(tags), [tags]);
  // The last chart with the filtered tag may have lost it, or respelled it.
  useEffect(() => {
    const spelled = tags.find((known) => hasTag([known], tagFilter)) ?? "";
    if (library && spelled !== tagFilter) setTagFilter(spelled);
  }, [library, tagFilter, tags]);
  const pickTag = (tag: string) =>
    setTagFilter((current) =>
      hasTag([current], tag) ? "" : (tags.find((known) => hasTag([known], tag)) ?? tag),
    );

  const shownSort = openBook ? bookSort : sort;
  const progression = useProgressionSearch(query, library);
  const matches = progression?.matches;
  const needle = progression ? "" : query;
  const keyless = charts.filter((chart) => !chart.key && !chart.error);
  const rows = useMemo(
    () => visibleCharts(
      matches ? charts.filter((chart) => matches[chart.path]) : charts,
      library?.recent ?? [], section, keyFilter, needle, shownSort, books, played, tagFilter,
    ),
    [books, charts, keyFilter, library?.recent, matches, needle, played, section, shownSort, tagFilter],
  );
  // Songs are only moved, and breaks only shown, while the list is the whole set in its own order.
  const wholeSet =
    !!openBook && shownSort.field === "set" && !query.trim() && keyFilter === "any" && !tagFilter;
  const setOrder = useSetOrder({
    book: openBook,
    active: wholeSet,
    rows,
    tableRef,
    setLibrary,
    reload: () => load(false),
    toast,
  });
  const setBreaks = useSetBreaks({
    book: wholeSet ? openBook : undefined,
    reload: () => load(false),
    toast,
    say: setDropMessage,
  });
  const addBreakAbove = (path: string) => {
    setBarMenu(null);
    setSelectedPaths([]);
    void setBreaks.add(openBook!, path);
  };

  const visiblePaths = useMemo(() => rows.map((chart) => chart.path), [rows]);
  const allVisibleSelected =
    visiblePaths.length > 0 && visiblePaths.every((path) => selectedSet.has(path));
  const someVisibleSelected =
    !allVisibleSelected && visiblePaths.some((path) => selectedSet.has(path));

  // Once the rows are back, scroll and focus where the user left off.
  useLayoutEffect(() => {
    if (restored.current || loading || !library) return;
    restored.current = true;
    const table = tableRef.current;
    if (!table) return;
    table.scrollTop = place.scrollTop;
    const index = rows.findIndex((chart) => chart.path === place.focusPath);
    table.querySelector<HTMLElement>(`[data-library-row="${index}"]`)?.focus();
  }, [library, loading, rows]);

  // A remembered folder or compilation may be gone by now.
  useEffect(() => {
    if (!library) return;
    const gone =
      (section.kind === "folder" &&
        !library.folders.some((folder) => folder.path === section.path)) ||
      (section.kind === "compilation" && !books.some((book) => book.id === section.id));
    if (gone) setSection({ kind: "all" });
  }, [books, library, section]);

  useEffect(() => {
    // Before the library (or a chord search) arrives there are no rows to prune against.
    if (!library || progression?.pending) return;
    setSelectedPaths((prev) => {
      const visible = new Set(visiblePaths);
      const next = prev.filter((path) => visible.has(path));
      return next.length === prev.length ? prev : next;
    });
    setAnchorPath((prev) => (prev && visiblePaths.includes(prev) ? prev : null));
  }, [library, progression?.pending, visiblePaths]);

  useEffect(() => {
    if (selectAllRef.current) {
      selectAllRef.current.indeterminate = someVisibleSelected;
    }
  }, [someVisibleSelected]);

  const toggleRow = (path: string) => {
    setSelectedPaths((prev) =>
      prev.includes(path) ? prev.filter((item) => item !== path) : [...prev, path],
    );
    setAnchorPath(path);
  };

  const selectRow = (event: React.MouseEvent, chart: LibraryChart) => {
    setBarMenu(null);
    if (event.shiftKey && anchorPath) {
      const from = rows.findIndex((item) => item.path === anchorPath);
      const to = rows.findIndex((item) => item.path === chart.path);
      if (from >= 0 && to >= 0) {
        const range = rows
          .slice(Math.min(from, to), Math.max(from, to) + 1)
          .map((item) => item.path);
        setSelectedPaths((prev) => Array.from(new Set([...prev, ...range])));
        return;
      }
    }
    if (event.ctrlKey || event.metaKey) {
      toggleRow(chart.path);
      return;
    }
    setSelectedPaths([chart.path]);
    setAnchorPath(chart.path);
  };

  const holdRow = (path: string) => {
    setBarMenu(null);
    setSelectedPaths((prev) => (prev.includes(path) ? prev : [...prev, path]));
    setAnchorPath(path);
  };

  const tapRow = (path: string) => {
    if (!selecting) return openChart(path);
    setBarMenu(null);
    toggleRow(path);
  };

  const clearSelection = () => {
    setBarMenu(null);
    setSelectedPaths([]);
    setAnchorPath(null);
  };
  // Android's Back leaves selection mode.
  useBackClose(selecting, clearSelection);

  const selectAllVisible = () => {
    if (allVisibleSelected) {
      const visible = new Set(visiblePaths);
      setSelectedPaths((prev) => prev.filter((path) => !visible.has(path)));
      return;
    }
    setSelectedPaths((prev) => Array.from(new Set([...prev, ...visiblePaths])));
    setAnchorPath(visiblePaths[visiblePaths.length - 1] ?? null);
  };

  const sortBy = (field: SortField) => {
    (openBook ? setBookSort : setSort)((prev) => {
      // A running order has no reverse.
      if (field === "set") return { field, direction: "asc" };
      if (prev.field === field) {
        return { field, direction: prev.direction === "asc" ? "desc" : "asc" };
      }
      return { field, direction: field === "edited" || field === "played" ? "desc" : "asc" };
    });
  };

  const refreshLibrary = async () => {
    await load(false);
    await editor.refreshTree(true);
  };

  const shownSet = (): SongSet => ({
    label: sectionLabel(section, library?.folders ?? [], books),
    charts: rows,
    compilation: openBook?.id,
    breaks: wholeSet ? openBook?.breaks : undefined,
  });

  const openChart = (path: string) => {
    place.focusPath = path;
    onOpenChart(path, shownSet());
  };

  const editChart = async (path: string) => {
    place.focusPath = path;
    if (openBook) return onEditInCompilation(path, shownSet());
    const opened = await editor.openFile(path);
    if (!opened) return;
    onOpenEditor();
  };

  const newChart = () => {
    editor.setNewChartOpen(true);
  };

  const openSelected = () => {
    if (selectedCharts.length !== 1) return;
    openChart(selectedCharts[0].path);
  };

  const editSelected = () => {
    if (selectedCharts.length !== 1) return;
    void editChart(selectedCharts[0].path);
  };

  const movePaths = async (paths: string[], folder: string) => {
    setBarMenu(null);
    endDrag();
    const chosen = charts.filter((chart) => paths.includes(chart.path));
    if (!chosen.length) return;
    // In a folder view the moved rows disappear; fade them while the files move.
    if (section.kind === "folder" && section.path !== folder) setLeaving(new Set(paths));
    const { moves, failures } = await moveLibraryFiles(chosen, folder);
    if (!moves.length) setLeaving(new Set());
    if (moves.length) {
      editor.followPaths(moves);
      setSelectedPaths(moves.map((move) => move.to));
      await refreshLibrary();
    }
    if (failures.length) {
      editor.toast(
        `Moved ${moves.length} of ${chosen.length}. Failed: ${failures.join("; ")}`,
        "error",
      );
      return;
    }
    if (moves.length) {
      editor.toast(`Moved ${moves.length} chart${moves.length === 1 ? "" : "s"}`, "success");
    } else {
      editor.toast("Those charts are already in that folder", "info");
    }
  };

  const moveSelected = (folder: string) =>
    movePaths(selectedCharts.map((chart) => chart.path), folder);

  const endDrag = () => {
    setDragPaths([]);
    setDropTarget(null);
    setDropMessage("");
  };

  const dragStart = (event: React.DragEvent, chart: LibraryChart) => {
    const paths = selectedSet.has(chart.path)
      ? selectedCharts.map((item) => item.path)
      : [chart.path];
    setDragPaths(paths);
    writeLibraryDrag(event.dataTransfer, paths);
    setLibraryDragImage(event.dataTransfer, chart.title, paths.length);
  };

  const dropHandlers = (
    target: string,
    effect: "move" | "copy",
    message: (count: number) => string,
    drop: (paths: string[]) => void,
  ) => ({
    onDragOver: (event: React.DragEvent) => {
      if (!hasLibraryDrag(event.dataTransfer)) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = effect;
    },
    onDragEnter: (event: React.DragEvent) => {
      if (!hasLibraryDrag(event.dataTransfer)) return;
      event.preventDefault();
      setDropTarget(target);
      setDropMessage(message(Math.max(1, dragPaths.length)));
    },
    onDragLeave: (event: React.DragEvent) => {
      // Moving onto the button's own icon or label is not leaving it.
      if (event.currentTarget.contains(event.relatedTarget as Node | null)) return;
      setDropTarget((current) => (current === target ? null : current));
    },
    onDrop: (event: React.DragEvent) => {
      if (!hasLibraryDrag(event.dataTransfer)) return;
      event.preventDefault();
      const paths = readLibraryDrag(event.dataTransfer);
      drop(paths.length ? paths : dragPaths);
    },
  });

  const folderDrop = (folder: string, label: string) =>
    dropHandlers(
      folder,
      "move",
      (count) => `Move ${counted(count)} to ${label}`,
      (paths) => void movePaths(paths, folder),
    );

  /** Right-click, the menu key and, by finger, a long press on a sidebar button. */
  const menuHandlers = (open: (element: HTMLElement, x?: number, y?: number) => void) => ({
    ...(touch ? longPress(open) : undefined),
    onContextMenu: (event: React.MouseEvent<HTMLElement>) => {
      event.preventDefault();
      open(event.currentTarget, event.clientX, event.clientY);
    },
    onKeyDown: (event: React.KeyboardEvent<HTMLElement>) => {
      if (event.key !== "ContextMenu" && !(event.shiftKey && event.key === "F10")) return;
      event.preventDefault();
      open(event.currentTarget);
    },
  });

  const addToBook = async (book: Compilation, paths: string[]) => {
    setBarMenu(null);
    endDrag();
    try {
      const { added } = await api.updateCompilation({ id: book.id, add: paths });
      await load(false);
      if (added.length) toast(`Added ${counted(added.length)} to ${book.name}`, "success");
      else {
        const those = paths.length === 1 ? "That chart is" : "Those charts are";
        toast(`${those} already in ${book.name}`, "info");
      }
    } catch (failure) {
      toast(`Could not add to ${book.name}: ${(failure as Error).message}`, "error");
    }
  };

  const newBook = async (paths: string[] = []) => {
    setBarMenu(null);
    const name = window.prompt("New compilation name:")?.trim();
    if (!name) return;
    try {
      const made = await api.createCompilation({ name, charts: paths.map((path) => ({ path })) });
      await load(false);
      setSection({ kind: "compilation", id: made.id });
      toast(
        paths.length
          ? `Added ${counted(paths.length)} to ${made.name}`
          : `Created compilation ${made.name}`,
        "success",
      );
    } catch (failure) {
      toast(`Could not create compilation: ${(failure as Error).message}`, "error");
    }
  };

  const star = async (paths: string[], on: boolean) => {
    const chosen = new Set(paths);
    // Shown at once; Drive takes a moment to store it.
    setLibrary(
      (current) =>
        current && {
          ...current,
          charts: current.charts.map((chart) =>
            chosen.has(chart.path) ? { ...chart, favourite: on } : chart,
          ),
        },
    );
    try {
      await setFavourites(paths, on);
      // The row has just left the view, so offer it back.
      if (!on && section.kind === "favourites") {
        toast(`Removed ${counted(paths.length)} from Favourites`, "success", {
          label: "Undo",
          run: () => void star(paths, true),
        });
      }
    } catch (failure) {
      toast(`Could not change favourites: ${(failure as Error).message}`, "error");
      await load(false);
    }
  };

  const removeFromBook = async (book: Compilation) => {
    try {
      const { removed } = await api.updateCompilation({ id: book.id, remove: selectedPaths });
      setSelectedPaths([]);
      await load(false);
      const undo = async () => {
        try {
          // A chart deleted meanwhile would fail the whole request.
          const present = new Set((await api.library()).charts.map((chart) => chart.path));
          const back = removed.filter((path) => present.has(path));
          await api.updateCompilation({
            id: book.id,
            add: back.map((path) => ({ path, copy: book.copies.includes(path) })),
            order: book.charts,
            ...(book.breaks && { breaks: book.breaks }),
          });
          await load(false);
          setSelectedPaths(back);
          toast(`Added ${counted(back.length)} back to ${book.name}`, "success");
        } catch (failure) {
          toast(`Could not undo: ${(failure as Error).message}`, "error");
        }
      };
      toast(`Removed ${counted(removed.length)} from ${book.name}`, "success", {
        label: "Undo",
        run: () => void undo(),
      });
    } catch (failure) {
      toast(`Could not remove from ${book.name}: ${(failure as Error).message}`, "error");
    }
  };

  const renameBook = async (book: Compilation) => {
    const name = window.prompt("Rename compilation to:", book.name)?.trim();
    if (!name || name === book.name) return;
    try {
      await api.updateCompilation({ id: book.id, name });
      await load(false);
      toast(`Renamed to ${name}`, "success");
    } catch (failure) {
      toast(`Could not rename: ${(failure as Error).message}`, "error");
    }
  };

  const deleteBook = async (book: Compilation) => {
    const question = `Delete the compilation “${book.name}”? The songs stay in your library. You can undo this for a few seconds.`;
    if (!window.confirm(question)) return;
    const wasOpen = openBook?.id === book.id;
    try {
      const { compilation } = await api.deleteCompilation(book.id);
      await load(false);
      const undo = async () => {
        try {
          const made = await api.createCompilation(compilation);
          await load(false);
          if (wasOpen) setSection({ kind: "compilation", id: made.id });
          toast(`Restored ${made.name}`, "success");
        } catch (failure) {
          toast(`Could not undo: ${(failure as Error).message}`, "error");
        }
      };
      toast(`Deleted compilation ${book.name}`, "success", {
        label: "Undo",
        run: () => void undo(),
      });
    } catch (failure) {
      toast(`Could not delete: ${(failure as Error).message}`, "error");
    }
  };

  const bookActions = (book: Compilation): ContextMenuItem[] => [
    {
      id: "export-set",
      label: "Export as one PDF",
      disabled: book.charts.length === 0,
      run: () => setSetBook({ book, print: false }),
    },
    {
      id: "print-set",
      label: "Print set",
      disabled: book.charts.length === 0,
      run: () => setSetBook({ book, print: true }),
    },
    {
      id: "setlist",
      label: "Print set list",
      disabled: !book.charts.length,
      run: () => void printSetList(book, toast),
    },
    {
      id: "break",
      label: "Add break at end…",
      disabled: !book.charts.length,
      run: () => void setBreaks.add(book, null),
    },
  ];

  const renameFolder = (path: string) =>
    editor.renameEntry(path, async (renamed) => {
      await refreshLibrary();
      // Stay in the open folder, also when a folder above it was renamed.
      if (section.kind === "folder" && `${section.path}/`.startsWith(`${path}/`))
        setSection({ kind: "folder", path: renamed + section.path.slice(path.length) });
    });

  /** `paths` are moved into the new folder. */
  const newFolder = async (paths: string[] = []) => {
    const wanted = window.prompt("New folder name:");
    if (!wanted) return;
    const name = wanted.trim().replace(/^\/+|\/+$/g, "");
    if (!name || name.split("/").some((part) => part === ".." || !part)) {
      editor.toast("That folder name is not valid", "error");
      return;
    }
    try {
      const made = await api.create(name, "", true);
      // The tree too: deleting the folder words its warning by it.
      await refreshLibrary();
      if (paths.length) await movePaths(paths, made.path);
      else editor.toast(`Created folder ${name}`, "success");
    } catch (failure) {
      editor.toast(`Could not create folder: ${(failure as Error).message}`, "error");
    }
  };

  const undoDelete = async (trashIds: string[]) => {
    const restored: string[] = [];
    const failures: string[] = [];
    for (const trashId of trashIds) {
      try {
        const result = await api.restore(trashId);
        restored.push(...result.restored.map((item) => item.path));
      } catch (failure) {
        failures.push((failure as Error).message);
      }
    }
    if (restored.length) {
      setSelectedPaths(restored);
      await refreshLibrary();
    }
    if (failures.length) {
      editor.toast(
        `Restored ${restored.length} of ${trashIds.length}. Failed: ${failures.join("; ")}`,
        "error",
      );
      return;
    }
    editor.toast(
      `Restored ${restored.length} chart${restored.length === 1 ? "" : "s"}`,
      "success",
    );
  };

  const confirmDelete = async () => {
    setDeleteOpen(false);
    if (!selectedCharts.length) return;
    setLeaving(new Set(selectedCharts.map((chart) => chart.path)));
    const { deleted, trashIds, failures } = await deleteLibraryFiles(selectedCharts);
    if (!deleted.length) setLeaving(new Set());
    if (deleted.length) {
      editor.forgetPaths(deleted, editor.tabs);
      setSelectedPaths([]);
      await refreshLibrary();
    }
    const undo = trashIds.length
      ? { label: "Undo", run: () => void undoDelete(trashIds) }
      : undefined;
    if (failures.length) {
      editor.toast(
        `Deleted ${deleted.length} of ${selectedCharts.length}. Failed: ${failures.join("; ")}`,
        "error",
        undo,
      );
      return;
    }
    editor.toast(
      `Deleted ${deleted.length} chart${deleted.length === 1 ? "" : "s"}`,
      "success",
      undo,
    );
  };

  const duplicateSelected = async () => {
    if (!selectedCharts.length) return;
    const existing = new Set(charts.map((chart) => chart.path));
    const { created, failures } = await duplicateLibraryFiles(selectedCharts, existing);
    if (created.length) {
      setSelectedPaths(created);
      await refreshLibrary();
    }
    if (failures.length) {
      editor.toast(
        `Duplicated ${created.length} of ${selectedCharts.length}. Failed: ${failures.join("; ")}`,
        "error",
      );
      return;
    }
    editor.toast(
      `Duplicated ${created.length} chart${created.length === 1 ? "" : "s"}`,
      "success",
    );
  };

  const copyLabel = editor.inDrive ? `Copy to ${localPlace("this device")}` : "Copy to Google Drive";
  const copySelected = () => void editor.copyToOther(selectedCharts.map((chart) => chart.path));

  const openRename = () => {
    if (selectedCharts.length !== 1) return;
    setRenameOpen(true);
  };

  const showRowMenu = (row: HTMLElement, chart: LibraryChart, x: number, y: number) => {
    row.focus();
    if (!selectedSet.has(chart.path)) {
      setSelectedPaths([chart.path]);
      setAnchorPath(chart.path);
    }
    const rect = row.getBoundingClientRect();
    setMenu({
      x: x || rect.left + 24,
      y: y || rect.bottom,
      label: `Actions for ${chart.title}`,
    });
  };

  const exportSelected = async (format: ExportFormat) => {
    const chosen = charts.filter((chart) => selectedSet.has(chart.path));
    if (!chosen.length) return;
    if (format === "chat") {
      const read = chosen.map((chart) => async () => ({
        source: (await api.readFile(chart.path)).source,
        name: chart.name,
      }));
      return copyAsText(read, editor.toast);
    }
    let progress: string | null = null;
    let exported = 0;
    let lastFilename = "";
    const failures: string[] = [];
    // Phones and tablets share a selection in one go.
    const together = touch && chosen.length > 1;
    const files: File[] = [];
    for (const [index, chart] of chosen.entries()) {
      if (chosen.length > 1) {
        if (progress) editor.dismissToast(progress);
        progress = editor.toast(`Exporting ${index + 1} of ${chosen.length}…`, "info");
      }
      try {
        const file = await api.readFile(chart.path);
        const options = { format, source: file.source, name: chart.name };
        if (together) files.push(await exportToFile(options));
        else lastFilename = (await downloadExport(options)).filename;
        exported += 1;
      } catch (failure) {
        failures.push(`${chart.name}: ${(failure as Error).message}`);
      }
    }
    if (progress) editor.dismissToast(progress);
    const shared = files.length ? await shareExports(files) : null;
    if (shared === "unsupported") files.forEach((file) => downloadBlob(file, file.name));
    if (failures.length) {
      editor.toast(
        `Exported ${exported} of ${chosen.length}. Failed: ${failures.join("; ")}`,
        "error",
      );
      return;
    }
    if (shared === "cancelled") return;
    toastExported(
      editor.toast,
      chosen.length === 1
        ? `Exported ${lastFilename}`
        : `Exported ${exported} chart${exported === 1 ? "" : "s"}`,
    );
  };

  const upload = async (files: FileList | File[]) => {
    const list = Array.from(files);
    const existing = charts.map((chart) => chart.path);
    let added = 0;
    for (const file of list) {
      if (!CHART_SUFFIXES.some((suffix) => file.name.toLowerCase().endsWith(suffix))) {
        editor.toast(`Skipped ${file.name}: not a chart file`, "warn");
        continue;
      }
      if (file.size > MAX_DROP_BYTES) {
        editor.toast(`Skipped ${file.name}: file is too large`, "warn");
        continue;
      }
      const stem = fileStem(file.name).replace(/[^\w.-]+/g, "-") || "chart";
      const path = uniqueName(existing, stem, ".txt");
      try {
        await api.create(path, await file.text());
        existing.push(path);
        added += 1;
      } catch (failure) {
        editor.toast(`Could not add ${file.name}: ${(failure as Error).message}`, "error");
      }
    }
    if (added) {
      await load(false);
      editor.toast(`Added ${added} chart${added === 1 ? "" : "s"}`, "success");
    }
  };

  /** What moving `path` takes along: the selection it is part of, else itself. */
  const withSelection = (path: string) => (selectedSet.has(path) ? selectedPaths : [path]);

  const onRowKeyDown = (event: React.KeyboardEvent<HTMLElement>, index: number) => {
    if (setOrder.active && event.altKey && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
      event.preventDefault();
      const chart = rows[index];
      if (chart) setOrder.step(withSelection(chart.path), event.key === "ArrowUp" ? -1 : 1);
      return;
    }
    if (event.key === "Enter") {
      event.preventDefault();
      const chart = rows[index];
      if (chart) openChart(chart.path);
      return;
    }
    if (event.key === " ") {
      event.preventDefault();
      const chart = rows[index];
      if (chart) toggleRow(chart.path);
      return;
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "a") {
      event.preventDefault();
      selectAllVisible();
      return;
    }
    if (event.key === "Escape") {
      event.preventDefault();
      setSelectedPaths([]);
      setAnchorPath(null);
      return;
    }
    if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10")) {
      event.preventDefault();
      const chart = rows[index];
      if (chart) showRowMenu(event.currentTarget as HTMLElement, chart, 0, 0);
      return;
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const next = event.key === "ArrowDown" ? index + 1 : index - 1;
      const row = document.querySelector<HTMLElement>(`[data-library-row="${next}"]`);
      row?.focus();
    }
  };

  const allStarred = selectedCharts.every((chart) => chart.favourite);
  const folderLabel = library?.folder || "folder";
  const filtering = query.trim() !== "" || keyFilter !== "any" || tagFilter !== "";
  const showAll = () => setSection({ kind: "all" });
  const clearFilters = () => {
    setQuery("");
    setKeyFilter("any");
    setTagFilter("");
  };

  const menuItems: ContextMenuItem[] = menu
    ? [
        {
          id: "open",
          label: "Open",
          disabled: selectedCharts.length !== 1,
          title: selectedCharts.length === 1 ? "Open the sheet" : "Select one chart to open",
          run: openSelected,
        },
        {
          id: "edit",
          label: "Edit",
          disabled: selectedCharts.length !== 1,
          title: selectedCharts.length === 1 ? "Open in the editor" : "Select one chart to edit",
          run: editSelected,
        },
        {
          id: "move",
          label: "Move to folder",
          command: "library.move",
          disabled: selectedCharts.length === 0,
          run: () => setBarMenu("move"),
        },
        {
          id: "add",
          label: "Add to compilation",
          disabled: selectedCharts.length === 0,
          run: () => setBarMenu("add"),
        },
        {
          id: "favourite",
          label: allStarred ? "Remove from favourites" : "Add to favourites",
          disabled: selectedCharts.length === 0,
          run: () => void star(selectedCharts.map((chart) => chart.path), !allStarred),
        },
        {
          id: "tags",
          label: "Tags…",
          disabled: selectedCharts.length === 0,
          run: () => setTagsOpen(true),
        },
        {
          id: "rename",
          label: "Rename",
          command: "library.rename",
          disabled: selectedCharts.length !== 1,
          title: selectedCharts.length === 1 ? "Rename this chart" : "Select one chart to rename",
          run: openRename,
        },
        {
          id: "duplicate",
          label: "Duplicate",
          command: "library.duplicate",
          disabled: selectedCharts.length === 0,
          run: () => void duplicateSelected(),
        },
        ...(editor.driveStatus?.connected
          ? [{
              id: "copy-drive",
              label: copyLabel,
              disabled: selectedCharts.length === 0,
              run: copySelected,
            }]
          : []),
        {
          id: "export",
          label: "Export",
          command: "export.menu",
          disabled: selectedCharts.length === 0,
          run: () => exportButtonRef.current?.click(),
        },
        ...(setOrder.active
          ? ([-1, 1] as const).map((step) => ({
              id: step < 0 ? "up" : "down",
              label: step < 0 ? "Move up" : "Move down",
              disabled: !setOrder.canStep(selectedPaths, step),
              run: () => setOrder.step(selectedPaths, step),
            }))
          : []),
        ...(wholeSet
          ? [{
              id: "break",
              label: "Add break above…",
              disabled: selectedCharts.length !== 1,
              run: () => addBreakAbove(selectedCharts[0].path),
            }]
          : []),
        ...(openBook
          ? [
              {
                id: "remove",
                label: "Remove from compilation",
                disabled: selectedCharts.length === 0,
                run: () => void removeFromBook(openBook),
              },
            ]
          : []),
        {
          id: "delete",
          label: openBook ? "Delete from library" : "Delete",
          command: "library.delete",
          disabled: selectedCharts.length === 0,
          run: () => setDeleteOpen(true),
        },
      ]
    : [];

  return (
    <div
      className={`home ${dragPaths.length ? "is-moving" : ""} ${hasCapo ? "has-capo" : ""} ${hasLength ? "has-time" : ""} ${hasPlayed ? "has-played" : ""} ${hasPlayed && shownSort.field === "played" ? "is-by-played" : ""}`}
      data-testid="home-screen"
    >
      <div className="sr-only" aria-live="polite" data-testid="home-drag-live">
        {dropMessage}
      </div>
      <div className="sr-only" aria-live="polite">{setOrder.message}</div>
      <aside className="home-sidebar" aria-label="Chart library">
        <div className="brand home-brand">chordc</div>
        <div className="home-create">
          <button type="button" className="button primary" aria-label="New chart" onClick={newChart}>
            <PlusIcon /> <span className="button-label">New chart</span>
          </button>
          <button
            type="button"
            className="button"
            onClick={() => void newFolder()}
            data-testid="home-new-folder"
            aria-label="New Folder"
          >
            <FolderPlusIcon /> <span className="button-label">New Folder</span>
          </button>
          <button type="button" className="button" aria-label="New compilation" onClick={() => void newBook()}>
            <BookIcon /> <span className="button-label">New compilation</span>
          </button>
          {editor.inDrive && (
            <button
              type="button"
              className="button"
              onClick={() =>
                editor.openFromDrive((opened) => (opened ? onOpenEditor() : void load(false)))
              }
              data-testid="home-open-drive"
              aria-label="Open from Google Drive…"
            >
              <FolderOpenIcon /> <span className="button-label">Open from Google Drive…</span>
            </button>
          )}
        </div>

        <div className="home-sections" ref={sectionsRef}>

        <nav className="home-nav" aria-label="Library sections">
          <button
            type="button"
            className={`home-nav-item ${section.kind === "all" ? "is-active" : ""} ${dropTarget === "" ? "is-drop-target" : ""}`}
            aria-current={section.kind === "all" ? "page" : undefined}
            onClick={() => setSection({ kind: "all" })}
            data-testid="home-all"
            {...folderDrop("", "All charts")}
          >
            <span><LibraryIcon /> All charts</span>
            <span className="home-count">{library?.counts.charts ?? 0}</span>
          </button>
          <button
            type="button"
            className={`home-nav-item ${section.kind === "favourites" ? "is-active" : ""}`}
            aria-current={section.kind === "favourites" ? "page" : undefined}
            onClick={() => setSection({ kind: "favourites" })}
          >
            <span><StarIcon /> Favourites</span>
            <span className="home-count">{charts.filter((chart) => chart.favourite).length}</span>
          </button>
          <button
            type="button"
            className={`home-nav-item ${section.kind === "recent" ? "is-active" : ""}`}
            aria-current={section.kind === "recent" ? "page" : undefined}
            onClick={() => setSection({ kind: "recent" })}
          >
            <span><ClockIcon /> Recent</span>
            <span className="home-count">{library?.recent.length ?? 0}</span>
          </button>
          <button
            type="button"
            className={`home-nav-item ${section.kind === "lyrics" ? "is-active" : ""}`}
            aria-current={section.kind === "lyrics" ? "page" : undefined}
            onClick={() => setSection({ kind: "lyrics" })}
          >
            <span><LyricsIcon /> Lyrics pages</span>
            <span className="home-count">{library?.counts.lyrics ?? 0}</span>
          </button>
        </nav>

        <div className="home-nav-label">Folders</div>
        <nav className="home-nav" aria-label="Folders">
          {(library?.folders ?? []).map((folder) => {
            const active = section.kind === "folder" && section.path === folder.path;
            const openMenu = (element: HTMLElement, x = 0, y = 0) => {
              const rect = element.getBoundingClientRect();
              element.focus();
              setFolderMenu({ x: x || rect.left + 24, y: y || rect.bottom, path: folder.path });
            };
            return (
              <button
                key={folder.path}
                type="button"
                className={`home-nav-item ${active ? "is-active" : ""} ${dropTarget === folder.path ? "is-drop-target" : ""}`}
                aria-current={active ? "page" : undefined}
                onClick={() => setSection({ kind: "folder", path: folder.path })}
                title={folder.path}
                {...menuHandlers(openMenu)}
                {...folderDrop(folder.path, folder.path)}
              >
                <span>
                  <span className="home-icon" aria-hidden="true">
                    {dropTarget === folder.path ? <FolderOpenIcon /> : <FolderIcon />}
                  </span>
                  {folder.name}
                </span>
                <span className="home-count">
                  {charts.filter((chart) => chart.folder === folder.path).length}
                </span>
              </button>
            );
          })}
          {library && library.folders.length === 0 && (
            <p className="home-nav-empty">No subfolders</p>
          )}
        </nav>

        <div className="home-nav-label">Compilations</div>
        <nav className="home-nav" aria-label="Compilations">
          {books.map((book) => {
            const active = openBook?.id === book.id;
            const key = bookKey(book.id);
            const openMenu = (element: HTMLElement, x = 0, y = 0) => {
              const rect = element.getBoundingClientRect();
              element.focus();
              setBookMenu({ x: x || rect.left + 24, y: y || rect.bottom, book });
            };
            return (
              <Fragment key={book.id}>
              <button
                type="button"
                className={`home-nav-item ${active ? "is-active" : ""} ${dropTarget === key ? "is-drop-target" : ""}`}
                aria-current={active ? "page" : undefined}
                onClick={() => setSection({ kind: "compilation", id: book.id })}
                title={book.name}
                {...menuHandlers(openMenu)}
                {...dropHandlers(
                  key,
                  "copy",
                  (count) => `Add ${counted(count)} to ${book.name}`,
                  (paths) => void addToBook(book, paths),
                )}
              >
                <span>
                  <BookIcon />
                  {book.name}
                </span>
                <span className="home-count">{book.charts.length}</span>
              </button>
              {touch && active && (
                <button
                  type="button"
                  className="home-nav-item home-book-more"
                  aria-label={`Actions for ${book.name}`}
                  onClick={(event) => openMenu(event.currentTarget)}
                >
                  ⋯
                </button>
              )}
              </Fragment>
            );
          })}
          {library && books.length === 0 && <p className="home-nav-empty">No compilations</p>}
        </nav>
        </div>

        <button type="button" className="home-nav-item home-demos" title="Demo sheets" onClick={() => editor.setDemosOpen(true)}>
          <span><PageIcon /> <span className="button-label">Demo sheets</span></span>
        </button>
        <button type="button" className="home-nav-item home-settings" onClick={() => editor.setOptionsOpen(true)}>
          <span><SettingsIcon /> <span className="button-label">Settings</span></span>
        </button>
        <FolderButton className="home-folder" folder={folderLabel} />
      </aside>

      <div
        className="home-main"
        onDragOver={(event) => {
          if (hasLibraryDrag(event.dataTransfer) || !event.dataTransfer.types.includes("Files")) return;
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false);
        }}
        onDrop={(event) => {
          if (hasLibraryDrag(event.dataTransfer)) return;
          event.preventDefault();
          setDragging(false);
          void upload(event.dataTransfer.files);
        }}
        data-testid="home-dropzone"
      >
        {dragging && (
          <div className="home-drop">
            <div>
              <UploadIcon size={24} />
              <strong>Drop to add to your library</strong>
              <span>Plain-text chart files ({CHART_SUFFIXES.slice(0, 4).join(", ")}…)</span>
            </div>
          </div>
        )}
        <header className="home-topbar">
          <label className="home-search">
            <span className="sr-only">Search charts</span>
            <SearchIcon />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={touch ? "Search" : "Songs, lyrics or chords: C F G"}
              onKeyDown={(event) => {
                // Put the on-screen keyboard away so the results show.
                if (touch && event.key === "Enter") event.currentTarget.blur();
              }}
              data-testid="home-search"
            />
          </label>
          <label className="home-select">
            <span className="sr-only">Filter by key</span>
            <select
              aria-label="Filter by key"
              value={keyFilter}
              onChange={(event) => setKeyFilter(event.target.value)}
            >
              <option value="any">Key: any</option>
              {keys.map((key) => (
                <option key={key} value={key}>Key: {key}</option>
              ))}
            </select>
          </label>
          {tags.length > 0 && (
            <label className="home-select home-tag-filter">
              <span className="sr-only">Filter by tag</span>
              <select
                aria-label="Filter by tag"
                value={tagFilter}
                onChange={(event) => setTagFilter(event.target.value)}
              >
                <option value="">Tag: any</option>
                {tags.map((tag) => (
                  <option key={tag} value={tag}>Tag: {tag}</option>
                ))}
              </select>
            </label>
          )}
          {keyless.length > 0 && (
            <button
              type="button"
              className="button home-missing-keys"
              aria-label={`Fill in missing keys (${keyless.length})`}
              title="Fill in missing keys"
              onClick={() => setKeysOpen(true)}
            >
              <PencilIcon />
              <span className="button-label">Add keys ({keyless.length})</span>
            </button>
          )}
          <span className="home-topbar-spacer" />
          <button
            type="button"
            className="icon-button"
            aria-label="Refresh library"
            title="Refresh library"
            onClick={() => void refreshLibrary()}
          >
            <RefreshIcon />
          </button>
          <button
            type="button"
            className="icon-button"
            aria-label="Open chart files"
            title="Open chart files"
            onClick={() => fileInput.current?.click()}
          >
            <UploadIcon />
          </button>
          <ExportMenu
            disabled={selectedCharts.length === 0}
            disabledTitle="Select a chart to export"
            onExport={(format) => void exportSelected(format)}
            buttonRef={exportButtonRef}
          />
        </header>

        {openBook && (
          <div
            className="home-setbar"
            role="toolbar"
            aria-label={`Actions for ${openBook.name}`}
            data-testid="home-setbar"
          >
            {bookActions(openBook).map((action) => (
              <button
                key={action.id}
                type="button"
                className="button"
                disabled={action.disabled}
                onClick={action.run}
                data-testid={`home-set-${action.id}`}
              >
                {action.label}
              </button>
            ))}
          </div>
        )}

        <div className="home-content">
          <section className="home-card" aria-label="Charts">
            {setTime && <p className="home-set-time" data-testid="home-set-time">{setTime}</p>}
            <div className="home-table-head" role="row">
              <span role="columnheader" className="home-check-cell">
                <input
                  ref={selectAllRef}
                  type="checkbox"
                  aria-label="Select all visible charts"
                  checked={allVisibleSelected}
                  disabled={rows.length === 0}
                  onChange={selectAllVisible}
                />
              </span>
              {openBook ? (
                <span role="presentation" className="home-col-title home-set-heads">
                  <SortHeader field="set" label="Set order" sort={shownSort} onSort={sortBy} />
                  <SortHeader field="title" label="Title" sort={shownSort} onSort={sortBy} />
                </span>
              ) : (
                <SortHeader field="title" label="Title" className="home-col-title" sort={sort} onSort={sortBy} />
              )}
              <span role="columnheader" className="home-col-artist">Artist</span>
              <SortHeader field="key" label="Key" className="home-col-key" sort={shownSort} onSort={sortBy} />
              {hasCapo && <span role="columnheader" className="home-col-capo">Capo</span>}
              {hasLength && <span role="columnheader" className="home-col-time">Length</span>}
              <SortHeader field="pages" label="Pages" className="home-col-pages" sort={shownSort} onSort={sortBy} />
              {hasPlayed && <SortHeader field="played" label="Played" className="home-col-played" sort={shownSort} onSort={sortBy} />}
              <SortHeader field="edited" label="Edited" className="home-col-edited" sort={shownSort} onSort={sortBy} />
            </div>

            {loading && (
              <LibraryLoading />
            )}
            {!loading && error && (
              <div className="home-state home-error" role="alert">
                <strong>Could not read the chart library.</strong>
                <span>{error}</span>
                <button type="button" className="button" onClick={() => void load()}>Try again</button>
              </div>
            )}
            {!loading && !error && charts.length === 0 && (
              <EmptyState
                testId="home-empty"
                title={`No charts in ${editor.inDrive ? "Google Drive" : localPlace("this folder")} yet.`}
                actions={
                  <>
                    <button type="button" className="button primary" onClick={newChart}>New chart</button>
                    <button type="button" className="button" onClick={() => editor.setDemosOpen(true)}>
                      Demo sheets
                    </button>
                    <button type="button" className="button" onClick={() => fileInput.current?.click()}>
                      Choose files
                    </button>
                  </>
                }
              >
                <span>
                  New here? The demo sheets show everything you can do.
                  {!touch && " You can also drop files here."}
                </span>
              </EmptyState>
            )}
            {!loading && !error && charts.length > 0 && rows.length === 0 && (
              progression ? (
                <ProgressionEmpty
                  search={progression}
                  narrowed={section.kind !== "all" || keyFilter !== "any" || tagFilter !== ""}
                  onClear={clearFilters}
                />
              ) : filtering ? (
                <EmptyState
                  title="No charts match."
                  actions={
                    <button type="button" className="button primary" onClick={clearFilters}>
                      Clear search
                    </button>
                  }
                >
                  <span>
                    Nothing{section.kind === "all" ? "" : " in this view"} has
                    {query.trim() && ` “${query.trim()}” in its title, artist, tags, key, file name or lyrics`}
                    {query.trim() && keyFilter !== "any" && " and"}
                    {keyFilter !== "any" && ` the key ${keyFilter}`}
                    {tagFilter && `${query.trim() || keyFilter !== "any" ? " and" : ""} the tag “${tagFilter}”`}.
                  </span>
                </EmptyState>
              ) : (
                <EmptyState
                  title={
                    section.kind === "favourites"
                      ? "No favourites yet."
                      : section.kind === "folder"
                      ? "This folder is empty."
                      : openBook
                        ? "This compilation is empty."
                        : "Nothing here yet."
                  }
                  actions={
                    <button type="button" className="button primary" onClick={showAll}>
                      Show all charts
                    </button>
                  }
                >
                  <span>
                    {section.kind === "favourites"
                      ? `${touch ? "Tap" : "Click"} the star on a chart to keep it here.`
                      : section.kind === "folder"
                      ? touch
                        ? "In All charts, press and hold a chart to select it, then choose Move to folder."
                        : "Drag charts onto it in the sidebar, or select them and choose Move to folder."
                      : openBook
                        ? touch
                          ? "In All charts, press and hold a chart to select it, then choose Add to compilation."
                          : "Drag charts onto it in the sidebar, or select them and choose Add to compilation."
                        : "Charts with lyrics in their front matter are listed here."}
                  </span>
                </EmptyState>
              )
            )}
            {!loading && !error && rows.length > 0 && (
              <div
                key={
                  section.kind === "folder"
                    ? `folder:${section.path}`
                    : section.kind === "compilation"
                      ? `compilation:${section.id}`
                      : section.kind
                }
                className="home-table"
                role="table"
                aria-label="Charts"
                data-testid="home-table"
                ref={tableRef}
                onScroll={(event) => {
                  place.scrollTop = event.currentTarget.scrollTop;
                }}
              >
                {rows.flatMap((chart, index) => [
                  ...setBreaks.rows(chart.path, (id) => setOrder.dropTarget(id, endDrag)),
                  <div
                    key={chart.path}
                    role="row"
                    tabIndex={0}
                    aria-selected={selectedSet.has(chart.path)}
                    data-library-row={index}
                    data-testid={`home-chart-${chart.path}`}
                    className={[
                      "home-row",
                      selectedSet.has(chart.path) && "is-selected",
                      dragPaths.includes(chart.path) && "is-dragged",
                      added.has(chart.path) && "is-new",
                      leaving.has(chart.path) && "is-leaving",
                      setOrder.dropClass(chart.path),
                    ].filter(Boolean).join(" ")}
                    draggable={!touch}
                    onDragStart={(event) => dragStart(event, chart)}
                    onDragEnd={() => {
                      endDrag();
                      setOrder.endDrag();
                    }}
                    {...setOrder.dropProps(chart.path, endDrag)}
                    onClick={(event) => (touch ? tapRow(chart.path) : selectRow(event, chart))}
                    {...(touch ? longPress(() => holdRow(chart.path)) : undefined)}
                    onFocus={() => {
                      place.focusPath = chart.path;
                    }}
                    onDoubleClick={touch ? undefined : () => openChart(chart.path)}
                    onContextMenu={(event) => {
                      event.preventDefault();
                      showRowMenu(
                        event.currentTarget,
                        chart,
                        event.clientX,
                        event.clientY,
                      );
                    }}
                    onKeyDown={(event) => onRowKeyDown(event, index)}
                  >
                    <span
                      role="cell"
                      className="home-check-cell"
                      // The whole cell is the checkbox's target: a near miss must not open.
                      onClick={
                        touch
                          ? (event) => {
                              event.stopPropagation();
                              if (event.target === event.currentTarget) toggleRow(chart.path);
                            }
                          : undefined
                      }
                    >
                      <input
                        type="checkbox"
                        aria-label={`Select ${chart.title}`}
                        checked={selectedSet.has(chart.path)}
                        onClick={(event) => event.stopPropagation()}
                        onChange={() => toggleRow(chart.path)}
                      />
                    </span>
                    <span role="cell" className="home-title-cell home-col-title">
                      <span className="home-title-main">
                        <span className="home-title-line">
                          {openBook && (
                            <span className="home-set-number">{openBook.charts.indexOf(chart.path) + 1}</span>
                          )}
                          <span className="home-title" title={chart.title}>{chart.title}</span>
                          <TagChips tags={chart.tags} active={tagFilter} onPick={pickTag} />
                          {copyOf.has(chart.path) && (
                            <span className="home-row-book" title={`Copy for ${copyOf.get(chart.path)}`}>
                              <span className="sr-only">Copy for </span>
                              {copyOf.get(chart.path)}
                            </span>
                          )}
                          {chart.errors > 0 && (
                            <span
                              className="home-row-error"
                              title={chart.error || "This chart could not be read or compiled"}
                            >
                              <AlertIcon />
                              <span className="sr-only">
                                Error: {chart.error || "this chart could not be read or compiled"}
                              </span>
                            </span>
                          )}
                        </span>
                        <LyricMatch chart={chart} query={needle} />
                        <FoundIn sections={matches?.[chart.path]} />
                      </span>
                      <FavouriteButton
                        className="home-star"
                        title={chart.title}
                        on={!!chart.favourite}
                        onToggle={(on) => void star([chart.path], on)}
                      />
                    </span>
                    <span role="cell" className="home-artist home-col-artist" title={chart.artist}>
                      {chart.artist}
                    </span>
                    <span role="cell" className="home-col-key"><KeySymbol value={chart.key} /></span>
                    {hasCapo && <span role="cell" className="home-col-capo">{chart.capo}</span>}
                    {hasLength && <SongLength chart={chart} />}
                    <span role="cell" className="home-col-pages">
                      {chart.pages || ""}
                    </span>
                    {hasPlayed && <PlayedCell played={played[chart.path]} />}
                    <span role="cell" className="home-edited home-col-edited">
                      <span className="home-edited-time">{relativeTime(chart.edited)}</span>
                      <RowEdit title={chart.title} onEdit={() => void editChart(chart.path)} />
                    </span>
                  </div>,
                ]).concat(setBreaks.rows(null, (id) => setOrder.dropTarget(id, endDrag)))}
              </div>
            )}

              {selecting && barReady && (
                <div className="home-selection-bar" role="toolbar" aria-label="Selected charts">
                  <div className="home-selection-actions">
                    <button
                      type="button"
                      className="button"
                      disabled={selectedCharts.length !== 1}
                      title={
                        selectedCharts.length === 1
                          ? "Open the sheet"
                          : "Select one chart to open"
                      }
                      onClick={openSelected}
                      data-testid="home-action-open"
                    >
                      Open
                    </button>
                    <button
                      type="button"
                      className="button"
                      disabled={selectedCharts.length !== 1}
                      title={
                        selectedCharts.length === 1
                          ? "Open in the editor"
                          : "Select one chart to edit"
                      }
                      onClick={editSelected}
                      data-testid="home-action-edit"
                    >
                      Edit
                    </button>
                    <span className="home-selection-divider" aria-hidden="true" />
                    {touch && setOrder.active && (
                      <>
                        {([-1, 1] as const).map((step) => (
                          <button
                            key={step}
                            type="button"
                            className="button"
                            disabled={!setOrder.canStep(selectedPaths, step)}
                            onClick={() => setOrder.step(selectedPaths, step)}
                          >
                            {step < 0 ? "Move up" : "Move down"}
                          </button>
                        ))}
                        <span className="home-selection-divider" aria-hidden="true" />
                      </>
                    )}
                    <SelectionMenu
                      label="Move to folder"
                      testId="home-action-move"
                      open={barMenu === "move"}
                      onOpen={(open) => setBarMenu(open ? "move" : null)}
                      items={[
                        { key: "", label: "Library root", run: () => void moveSelected("") },
                        ...(library?.folders ?? []).map((folder) => ({
                          key: folder.path,
                          label: folder.path,
                          run: () => void moveSelected(folder.path),
                        })),
                      ]}
                      create={{
                        label: "New folder…",
                        run: () => void newFolder(selectedCharts.map((chart) => chart.path)),
                      }}
                    />
                    <SelectionMenu
                      label="Add to compilation"
                      testId="home-action-add"
                      open={barMenu === "add"}
                      onOpen={(open) => setBarMenu(open ? "add" : null)}
                      items={books.map((book) => ({
                        key: book.id,
                        label: book.name,
                        run: () => void addToBook(book, selectedCharts.map((chart) => chart.path)),
                      }))}
                      create={{
                        label: "New compilation…",
                        run: () => void newBook(selectedCharts.map((chart) => chart.path)),
                      }}
                    />
                    <button
                      type="button"
                      className="button"
                      onClick={() => {
                        setBarMenu(null);
                        setTagsOpen(true);
                      }}
                      data-testid="home-action-tags"
                    >
                      Tags
                    </button>
                    {touch && (
                      <>
                        <button
                          type="button"
                          className="button"
                          disabled={selectedCharts.length !== 1}
                          onClick={openRename}
                        >
                          Rename
                        </button>
                        <button type="button" className="button" onClick={() => void duplicateSelected()}>
                          Duplicate
                        </button>
                      </>
                    )}
                    {editor.driveStatus?.connected && (
                      <button
                        type="button"
                        className="button"
                        onClick={copySelected}
                        data-testid="home-action-copy"
                      >
                        {copyLabel}
                      </button>
                    )}
                    {wholeSet && selectedCharts.length === 1 && (
                      <button
                        type="button"
                        className="button"
                        onClick={() => addBreakAbove(selectedCharts[0].path)}
                        data-testid="home-action-break"
                      >
                        Add break above
                      </button>
                    )}
                    {openBook && (
                      <button
                        type="button"
                        className="button"
                        onClick={() => void removeFromBook(openBook)}
                        data-testid="home-action-remove"
                      >
                        Remove from compilation
                      </button>
                    )}
                    {(!openBook || touch) && (
                      <button
                        type="button"
                        className="button danger"
                        onClick={() => setDeleteOpen(true)}
                        data-testid="home-action-delete"
                      >
                        {openBook ? "Delete from library" : "Delete"}
                      </button>
                    )}
                  </div>
                  <span className="home-selection-count" aria-live="polite">
                    {selectedCharts.length} selected of {rows.length}
                  </span>
                  {touch && (
                    <button
                      type="button"
                      className="icon-button home-selection-clear"
                      aria-label="Clear selection"
                      onClick={clearSelection}
                    >
                      <CloseIcon />
                    </button>
                  )}
                </div>
              )}
          </section>
        </div>

        {menu && (
          <ContextMenu
            x={menu.x}
            y={menu.y}
            label={menu.label}
            items={menuItems}
            onClose={() => setMenu(null)}
          />
        )}

        {setBreaks.menu}

        {bookMenu && (
          <ContextMenu
            x={bookMenu.x}
            y={bookMenu.y}
            label={`Actions for ${bookMenu.book.name}`}
            items={[
              ...bookActions(bookMenu.book),
              { id: "rename", label: "Rename", run: () => void renameBook(bookMenu.book) },
              { id: "delete", label: "Delete", run: () => void deleteBook(bookMenu.book) },
            ]}
            onClose={() => setBookMenu(null)}
          />
        )}

        {folderMenu && (
          <ContextMenu
            x={folderMenu.x}
            y={folderMenu.y}
            label={`Actions for ${folderMenu.path}`}
            items={[
              { id: "rename", label: "Rename", run: () => void renameFolder(folderMenu.path) },
              {
                id: "delete",
                label: "Delete",
                run: () => void editor.deleteEntry(folderMenu.path, refreshLibrary),
              },
            ]}
            onClose={() => setFolderMenu(null)}
          />
        )}

        {setBook && (
          <SetBookDialog
            name={setBook.book.name}
            breaks={setBook.book.breaks}
            print={setBook.print}
            sort={bookSort}
            // Every song, whatever the search or key filter hides just now.
            songs={visibleCharts(charts, [], { kind: "compilation", id: setBook.book.id }, "any", "", bookSort, books, played)}
            onClose={() => setSetBook(null)}
          />
        )}

        {tagsOpen && selectedCharts.length > 0 && (
          <TagsDialog
            charts={selectedCharts}
            tags={tags}
            onClose={() => setTagsOpen(false)}
            onSaved={() => load(false)}
          />
        )}

        {renameOpen && selectedChart && (
          <LibraryRenameDialog
            file={selectedChart}
            byTitle
            testId="home-rename-dialog"
            onClose={() => setRenameOpen(false)}
            onRenamed={(path) => {
              setSelectedPaths([path]);
              void refreshLibrary();
            }}
          />
        )}

        {keysOpen && (
          <MissingKeysDialog
            charts={keyless}
            onClose={() => setKeysOpen(false)}
            onWritten={() => void refreshLibrary()}
          />
        )}

        {deleteOpen && (
          <LibraryDeleteDialog
            files={selectedCharts}
            testId="home-delete-dialog"
            confirmTestId="home-delete-confirm"
            onClose={() => setDeleteOpen(false)}
            onConfirm={confirmDelete}
          />
        )}

        <input
          ref={fileInput}
          type="file"
          accept={CHART_SUFFIXES.join(",")}
          multiple
          hidden
          onChange={(event) => {
            if (event.target.files) void upload(event.target.files);
            event.target.value = "";
          }}
        />
      </div>
    </div>
  );
}
