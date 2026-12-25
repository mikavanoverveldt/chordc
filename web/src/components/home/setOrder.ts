/** Reordering a compilation's running order: by drag, Alt+Up/Down or Move up/down. */
import {
  useLayoutEffect,
  useRef,
  useState,
  type Dispatch,
  type DragEvent,
  type RefObject,
  type SetStateAction,
} from "react";
import { api } from "../../api/client";
import type { Compilation, LibraryChart, LibraryResponse } from "../../api/types";
import { errorMessage } from "../../app/toasts";
import type { ToastKind } from "../../app/types";
import { hasLibraryDrag, readLibraryDrag } from "../../lib/drag";
import { splitBreaks, withBreaks } from "../../lib/setBreaks";

/** `order` with each of `paths` one place up or down; a block at the end stays. */
export function stepOrder(order: string[], paths: string[], step: -1 | 1): string[] {
  const chosen = new Set(paths);
  // Walk from the end being moved towards, so a block travels together.
  const next = step < 0 ? [...order] : [...order].reverse();
  for (let i = 1; i < next.length; i += 1) {
    if (chosen.has(next[i]) && !chosen.has(next[i - 1])) {
      [next[i - 1], next[i]] = [next[i], next[i - 1]];
    }
  }
  return step < 0 ? next : next.reverse();
}

/** `order` with `paths` moved, keeping their order, to just before or after `target`. */
export function dropOrder(order: string[], paths: string[], target: string, after: boolean): string[] {
  if (paths.includes(target)) return order;
  const moved = order.filter((path) => paths.includes(path));
  const rest = order.filter((path) => !paths.includes(path));
  rest.splice(rest.indexOf(target) + (after ? 1 : 0), 0, ...moved);
  return rest;
}

export type DividerDrop = {
  dropClass?: string;
  onDragOver?: (event: DragEvent) => void;
  onDragLeave?: (event: DragEvent) => void;
  onDrop?: (event: DragEvent) => void;
};

export function useSetOrder({
  book,
  active,
  rows,
  tableRef,
  setLibrary,
  reload,
  toast,
}: {
  book: Compilation | undefined;
  active: boolean;
  rows: LibraryChart[];
  tableRef: RefObject<HTMLDivElement | null>;
  setLibrary: Dispatch<SetStateAction<LibraryResponse | null>>;
  reload: () => Promise<void>;
  toast: (message: string, kind?: ToastKind) => unknown;
}) {
  const [over, setOver] = useState<{ path: string; after: boolean } | null>(null);
  const [message, setMessage] = useState("");
  /** The row to bring back into view once the list is redrawn. */
  const follow = useRef<{ path: string; focus: boolean } | null>(null);

  // Moving a row in the page can drop its focus.
  useLayoutEffect(() => {
    const wanted = follow.current;
    if (!wanted) return;
    follow.current = null;
    const index = rows.findIndex((chart) => chart.path === wanted.path);
    const row = tableRef.current?.querySelector<HTMLElement>(`[data-library-row="${index}"]`);
    if (wanted.focus) row?.focus();
    row?.scrollIntoView?.({ block: "nearest" });
  }, [rows, tableRef]);

  // Breaks are entries too: a song moved past one changes set, and no other song does.
  const list = book ? withBreaks(book.charts, book.breaks) : [];

  const save = async (moved: string[], paths: string[]) => {
    if (!book || moved.every((entry, i) => entry === list[i])) return;
    const { order: next, breaks } = splitBreaks(moved, book.breaks);
    const changed = { charts: next, ...(book.breaks && { breaks }) };
    const first = next.find((path) => paths.includes(path))!;
    const title = rows.find((chart) => chart.path === first)?.title ?? first;
    setMessage(`Moved ${title} to ${next.indexOf(first) + 1} of ${next.length}`);
    follow.current = {
      path: first,
      // A button that was pressed keeps the focus, to be pressed again.
      focus: !(document.activeElement instanceof HTMLButtonElement),
    };
    // Shown at once: Drive takes a while to save.
    setLibrary(
      (library) =>
        library && {
          ...library,
          compilations: library.compilations.map((item) =>
            item.id === book.id ? { ...item, ...changed } : item,
          ),
        },
    );
    try {
      await api.updateCompilation({ id: book.id, order: next, ...(book.breaks && { breaks }) });
    } catch (failure) {
      toast(`Could not reorder ${book.name}: ${errorMessage(failure)}`, "error");
      await reload();
    }
  };

  const endDrag = () => setOver(null);

  const dropClass = (id: string) =>
    over?.path === id ? (over.after ? "is-drop-after" : "is-drop-before") : undefined;

  /** For a row that can be dropped beside; `dropped` ends the list's own drag state. */
  const dropProps = (id: string, dropped: () => void) => {
    if (!active || !book) return undefined;
    const below = (event: DragEvent) => {
      const box = event.currentTarget.getBoundingClientRect();
      return event.clientY > box.top + box.height / 2;
    };
    return {
      onDragOver: (event: DragEvent) => {
        if (!hasLibraryDrag(event.dataTransfer)) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = "move";
        const after = below(event);
        if (over?.path !== id || over.after !== after) setOver({ path: id, after });
      },
      onDragLeave: (event: DragEvent) => {
        if (event.currentTarget.contains(event.relatedTarget as Node | null)) return;
        setOver((current) => (current?.path === id ? null : current));
      },
      onDrop: (event: DragEvent) => {
        if (!hasLibraryDrag(event.dataTransfer)) return;
        event.preventDefault();
        const paths = readLibraryDrag(event.dataTransfer);
        endDrag();
        dropped();
        void save(dropOrder(list, paths, id, below(event)), paths);
      },
    };
  };

  return {
    active: active && !!book,
    message,
    endDrag,
    canStep: (paths: string[], step: -1 | 1) =>
      stepOrder(list, paths, step).some((entry, i) => entry !== list[i]),
    step: (paths: string[], step: -1 | 1) => void save(stepOrder(list, paths, step), paths),
    dropClass,
    dropProps,
    /** A divider row's class and drop handlers together. */
    dropTarget: (id: string, dropped: () => void): DividerDrop => ({
      dropClass: dropClass(id),
      ...dropProps(id, dropped),
    }),
  };
}
