import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useEditor } from "../app/store";
import { useTouch } from "../lib/touch";
import { localPlace } from "../lib/host";
import type { FileEntry } from "../api/types";
import {
  deleteLibraryFiles,
  duplicateLibraryFiles,
  libraryFileFromPath,
  moveLibraryFiles,
  restoreLibraryFiles,
  type LibraryFile,
} from "../lib/libraryOps";
import {
  hasLibraryDrag,
  readLibraryDrag,
  setLibraryDragImage,
  writeLibraryDrag,
} from "../lib/drag";
import { ContextMenu, type ContextMenuItem } from "./ContextMenu";
import { FolderButton } from "./FolderButton";
import { LibraryDeleteDialog } from "./LibraryDeleteDialog";
import { LibraryRenameDialog } from "./LibraryRenameDialog";
import { Modal } from "./Modal";
import {
  ChevronRightIcon,
  CloseIcon,
  FilePlusIcon,
  FolderOpenIcon,
  FolderPlusIcon,
  PencilIcon,
  RefreshIcon,
  SearchIcon,
  TrashIcon,
} from "./icons";
import { reducedMotion } from "./overlay";

function sortEntries(entries: FileEntry[]): FileEntry[] {
  return [...entries].sort((a, b) => {
    if (a.kind !== b.kind) return a.kind === "folder" ? -1 : 1;
    return a.name.localeCompare(b.name, undefined, { sensitivity: "base", numeric: true });
  });
}

const INDENT = 12;
const TAIL = 7;

const parentOf = (path: string) => path.slice(0, Math.max(0, path.lastIndexOf("/")));

/**
 * A tree label that truncates in the middle, so the end of a long name
 * (version, key, copy number) stays readable, with filter matches marked.
 */
function TreeLabel({ name, filter }: { name: string; filter: string }) {
  const text = name.replace(/\.txt$/i, "");
  const lower = text.toLowerCase();
  const marks: Array<[number, number]> = [];
  for (let at = filter ? lower.indexOf(filter) : -1; at >= 0; at = lower.indexOf(filter, at + filter.length)) {
    marks.push([at, at + filter.length]);
  }
  const part = (from: number, to: number) => {
    const out: React.ReactNode[] = [];
    let done = from;
    for (const [start, end] of marks) {
      const a = Math.max(start, from);
      const b = Math.min(end, to);
      if (a >= b) continue;
      out.push(text.slice(done, a), <mark key={a}>{text.slice(a, b)}</mark>);
      done = b;
    }
    out.push(text.slice(done, to));
    return out;
  };
  // Keep the last word or two whole; fall back to a fixed tail.
  const word = text.lastIndexOf(" ", text.length - 5);
  const split =
    text.length <= TAIL * 2 ? text.length : word >= text.length - TAIL * 2 ? word : text.length - TAIL;
  return (
    <span className="tree-label">
      <span className="tree-head">{part(0, split)}</span>
      {split < text.length && <span className="tree-tail">{part(split, text.length)}</span>}
    </span>
  );
}

type MenuState = {
  x: number;
  y: number;
  label: string;
  kind: "file" | "folder" | "empty";
  entry?: FileEntry;
};

export function Sidebar() {
  const editor = useEditor();
  const touch = useTouch();
  const [query, setQuery] = useState("");
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [menu, setMenu] = useState<MenuState | null>(null);
  const [renameFile, setRenameFile] = useState<LibraryFile | null>(null);
  const [deleteFiles, setDeleteFiles] = useState<LibraryFile[] | null>(null);
  const [moveFile, setMoveFile] = useState<LibraryFile | null>(null);
  const [dragTarget, setDragTarget] = useState<string | null>(null);
  const [dragMessage, setDragMessage] = useState("");
  const [dragging, setDragging] = useState<string | null>(null);
  /** Folder last opened or closed with the pointer; only that one animates. */
  const [toggled, setToggled] = useState<string | null>(null);
  const listRef = useRef<HTMLDivElement | null>(null);
  const focusPath = useRef<string | null>(null);
  const rowTops = useRef(new Map<string, number>());
  const slide = useRef(false);
  const slidTree = useRef(editor.tree);
  const activePath = editor.activeTab?.path ?? null;

  // Paths that appeared in the latest tree of the same folder fade in once.
  const [seen, setSeen] = useState({ tree: editor.tree, added: new Set<string>() });
  if (seen.tree !== editor.tree) {
    const before = seen.tree?.folder === editor.tree?.folder ? seen.tree : null;
    const old = new Set(before?.entries.map((entry) => entry.path));
    const added = before ? (editor.tree?.entries ?? []).map((entry) => entry.path).filter((path) => !old.has(path)) : [];
    setSeen({ tree: editor.tree, added: new Set(added) });
  }

  const entries = useMemo(() => editor.tree?.entries ?? [], [editor.tree]);
  const byParent = useMemo(() => {
    const map = new Map<string, FileEntry[]>();
    for (const entry of entries) {
      const parts = entry.path.split("/");
      const parent = parts.length > 1 ? parts.slice(0, -1).join("/") : "";
      const list = map.get(parent) || [];
      list.push(entry);
      map.set(parent, list);
    }
    for (const [key, list] of map) map.set(key, sortEntries(list));
    return map;
  }, [entries]);

  const folders = useMemo(
    () => entries.filter((entry) => entry.kind === "folder"),
    [entries],
  );

  const filter = query.trim().toLowerCase();
  const matches = (entry: FileEntry) =>
    !filter || entry.path.toLowerCase().includes(filter);
  const subtreeMatches = (path: string) =>
    !filter ||
    entries.some((entry) => entry.path.startsWith(path + "/") && matches(entry));

  const toggleFolder = (path: string, pointer = false) => {
    slide.current = pointer;
    setToggled(pointer ? path : null);
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  };

  // Reveal the chart being edited.
  useEffect(() => {
    if (!activePath) return;
    setCollapsed((prev) => {
      const next = new Set([...prev].filter((path) => !activePath.startsWith(path + "/")));
      return next.size === prev.size ? prev : next;
    });
    requestAnimationFrame(() =>
      listRef.current?.querySelector(".tree-name[aria-current]")?.scrollIntoView?.({ block: "nearest" }),
    );
  }, [activePath]);

  // A collapsed folder opens when a drag rests on it.
  useEffect(() => {
    if (!dragTarget || !collapsed.has(dragTarget)) return;
    const timer = window.setTimeout(() => toggleFolder(dragTarget, true), 600);
    return () => window.clearTimeout(timer);
  }, [dragTarget, collapsed]);

  const treeButtons = () =>
    Array.from(listRef.current?.querySelectorAll<HTMLButtonElement>(".tree-name") ?? []);

  /** One tab stop for the whole tree: the focused row, else the open chart. */
  const syncTabStops = () => {
    const buttons = treeButtons();
    const current =
      buttons.find((button) => button.dataset.path === focusPath.current) ??
      buttons.find((button) => button.hasAttribute("aria-current")) ??
      buttons[0];
    for (const button of buttons) {
      const stop = button === current ? 0 : -1;
      button.tabIndex = stop;
      button.parentElement
        ?.querySelectorAll<HTMLButtonElement>(".tree-actions button")
        .forEach((action) => (action.tabIndex = stop));
    }
  };

  // After rows are added, removed or folded, slide the others into place.
  useLayoutEffect(() => {
    syncTabStops();
    const list = listRef.current;
    if (!list) return;
    const move = (slide.current || slidTree.current !== editor.tree) && !reducedMotion();
    slide.current = false;
    slidTree.current = editor.tree;
    const origin = list.getBoundingClientRect().top - list.scrollTop;
    const tops = new Map<string, number>();
    for (const button of treeButtons()) {
      const row = button.parentElement as HTMLElement;
      const path = button.dataset.path as string;
      const top = row.getBoundingClientRect().top - origin;
      tops.set(path, top);
      const from = rowTops.current.get(path);
      if (move && from !== undefined && Math.abs(from - top) > 1) {
        row.animate?.(
          [{ transform: `translateY(${from - top}px)` }, { transform: "none" }],
          { duration: 140, easing: "cubic-bezier(0.23, 1, 0.32, 1)" },
        );
      }
    }
    rowTops.current = tops;
  });

  const onTreeKeyDown = (event: React.KeyboardEvent, entry: FileEntry) => {
    const button = event.currentTarget as HTMLButtonElement;
    const buttons = treeButtons();
    const index = buttons.indexOf(button);
    const folder = entry.kind === "folder";
    const closed = folder && collapsed.has(entry.path) && !filter;
    let next: HTMLElement | null | undefined;
    if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10")) {
      const rect = button.getBoundingClientRect();
      openMenu(entry, rect.left + 24, rect.bottom);
    } else if (event.key === "ArrowDown") next = buttons[index + 1];
    else if (event.key === "ArrowUp") next = buttons[index - 1];
    else if (event.key === "Home") next = buttons[0];
    else if (event.key === "End") next = buttons[buttons.length - 1];
    else if (event.key === "ArrowRight") {
      if (closed) toggleFolder(entry.path);
      else if (folder && buttons[index + 1]?.dataset.path?.startsWith(entry.path + "/")) next = buttons[index + 1];
    } else if (event.key === "ArrowLeft") {
      if (folder && !closed && !filter) toggleFolder(entry.path);
      else next = buttons.find((item) => item.dataset.path === parentOf(entry.path));
    } else if (event.key === "F2") void editor.renameEntry(entry.path);
    else if (event.key === "Delete") void editor.deleteEntry(entry.path);
    else return;
    event.preventDefault();
    next?.focus();
  };

  const fileFor = (entry: FileEntry): LibraryFile => libraryFileFromPath(entry.path);

  const movePaths = async (paths: string[], folder: string) => {
    setMoveFile(null);
    endDrag();
    const files = entries
      .filter((entry) => entry.kind === "file" && paths.includes(entry.path))
      .map(fileFor);
    if (!files.length) return;
    const { moves, failures } = await moveLibraryFiles(files, folder);
    if (moves.length) {
      editor.followPaths(moves);
      await editor.refreshTree(true);
    }
    if (failures.length) {
      editor.toast(
        `Moved ${moves.length} of ${files.length}. Failed: ${failures.join("; ")}`,
        "error",
      );
      return;
    }
    if (moves.length) {
      editor.toast(`Moved ${moves.length} chart${moves.length === 1 ? "" : "s"}`, "success");
    } else {
      editor.toast("That chart is already in that folder", "info");
    }
  };

  const duplicateFile = useCallback(async (file: LibraryFile) => {
    const existing = new Set(
      entries.filter((entry) => entry.kind === "file").map((entry) => entry.path),
    );
    const { created, failures } = await duplicateLibraryFiles([file], existing);
    if (created.length) {
      await editor.refreshTree(true);
      if (created[0]) await editor.openFile(created[0]);
    }
    if (failures.length) {
      editor.toast(`Duplicate failed: ${failures.join("; ")}`, "error");
      return;
    }
    editor.toast("Duplicated chart", "success");
  }, [editor, entries]);

  const confirmDelete = async () => {
    const files = deleteFiles ?? [];
    setDeleteFiles(null);
    if (!files.length) return;
    const { deleted, trashIds, failures } = await deleteLibraryFiles(files);
    if (deleted.length) {
      editor.forgetPaths(deleted, editor.tabs);
      await editor.refreshTree(true);
    }
    const undo = trashIds.length
      ? {
          label: "Undo",
          run: () => {
            void (async () => {
              const restored = await restoreLibraryFiles(trashIds);
              if (restored.restored.length) {
                await editor.refreshTree(true);
              }
              if (restored.failures.length) {
                editor.toast(
                  `Restored ${restored.restored.length} of ${trashIds.length}. Failed: ${restored.failures.join("; ")}`,
                  "error",
                );
                return;
              }
              editor.toast(
                `Restored ${restored.restored.length} chart${restored.restored.length === 1 ? "" : "s"}`,
                "success",
              );
            })();
          },
        }
      : undefined;
    if (failures.length) {
      editor.toast(
        `Deleted ${deleted.length} of ${files.length}. Failed: ${failures.join("; ")}`,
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

  const createFolder = async (parent: string) => {
    const name = window.prompt("New folder name:", "charts");
    if (!name) return;
    await editor.createEntry(parent ? `${parent}/${name}` : name, "", true);
  };

  const openMenu = (entry: FileEntry, x: number, y: number) => {
    listRef.current?.querySelector<HTMLElement>(`[data-path="${entry.path.replace(/["\\]/g, "\\$&")}"]`)?.focus();
    setMenu({
      x,
      y,
      label: `Actions for ${entry.name}`,
      kind: entry.kind === "folder" ? "folder" : "file",
      entry,
    });
  };

  const endDrag = () => {
    setDragTarget(null);
    setDragging(null);
    setDragMessage("");
  };

  /** Drop on a folder or its contents moves there; elsewhere in the list, to the root. */
  const dropHandlers = (folder: string) => {
    const over = (event: React.DragEvent) => {
      if (!hasLibraryDrag(event.dataTransfer)) return false;
      event.preventDefault();
      event.stopPropagation();
      event.dataTransfer.dropEffect = "move";
      if (dragTarget !== folder) {
        setDragTarget(folder);
        setDragMessage(`Move chart to ${folder || "the library root"}`);
      }
      return true;
    };
    return {
      onDragOver: over,
      onDragEnter: over,
      onDrop: (event: React.DragEvent) => {
        if (!over(event)) return;
        void movePaths(readLibraryDrag(event.dataTransfer), folder);
      },
    };
  };

  const menuItems: ContextMenuItem[] = useMemo(() => {
    if (!menu) return [];
    if (menu.kind === "file" && menu.entry) {
      const entry = menu.entry;
      const file = fileFor(entry);
      return [
        {
          id: "open",
          label: "Open",
          command: "library.open",
          run: () => void editor.openFile(entry.path),
        },
        {
          id: "move",
          label: "Move to folder",
          command: "library.move",
          run: () => setMoveFile(file),
        },
        {
          id: "rename",
          label: "Rename",
          command: "library.rename",
          run: () => setRenameFile(file),
        },
        {
          id: "duplicate",
          label: "Duplicate",
          command: "library.duplicate",
          run: () => void duplicateFile(file),
        },
        ...(editor.driveStatus?.connected
          ? [{
              id: "copy-drive",
              label: editor.inDrive ? `Copy to ${localPlace("this device")}` : "Copy to Google Drive",
              run: () => void editor.copyToOther([entry.path]),
            }]
          : []),
        {
          id: "delete",
          label: "Delete",
          command: "library.delete",
          run: () => setDeleteFiles([file]),
        },
      ];
    }
    if (menu.kind === "folder" && menu.entry) {
      const entry = menu.entry;
      return [
        {
          id: "new-chart",
          label: "New chart here",
          run: () => editor.setNewChartOpen({ folder: entry.path }),
        },
        {
          id: "new-folder",
          label: "New folder here",
          run: () => void createFolder(entry.path),
        },
        {
          id: "rename-folder",
          label: "Rename",
          run: () => void editor.renameEntry(entry.path),
        },
        {
          id: "delete-folder",
          label: "Delete",
          run: () => void editor.deleteEntry(entry.path),
        },
      ];
    }
    return [
      {
        id: "new-chart-root",
        label: "New chart",
        run: () => editor.setNewChartOpen({ folder: "" }),
      },
      {
        id: "new-folder-root",
        label: "New folder",
        run: () => void createFolder(""),
      },
      ...(editor.inDrive
        ? [{ id: "open-drive", label: "Open from Google Drive…", run: () => editor.openFromDrive() }]
        : []),
    ];
    // The menu handlers close over the current editor state.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [menu, entries, editor]);

  const renderEntries = (parent: string, depth: number): React.ReactNode =>
    (byParent.get(parent) || [])
      .filter((entry) => matches(entry) || (entry.kind === "folder" && subtreeMatches(entry.path)))
      .map((entry) => {
        const folder = entry.kind === "folder";
        const open = folder && (!collapsed.has(entry.path) || Boolean(filter));
        const tab = folder ? undefined : editor.tabs.find((item) => item.path === entry.path);
        const dirty = folder
          ? !open && editor.tabs.some((item) => item.path?.startsWith(entry.path + "/") && editor.isDirty(item))
          : Boolean(tab && editor.isDirty(tab));
        const kind = folder ? "folder " : "";
        return (
          <li key={entry.path} className={folder && dragTarget === entry.path ? "is-drop-target" : undefined} {...(folder ? dropHandlers(entry.path) : {})}>
            <div
              className={[
                "tree-row",
                folder && "folder-row",
                dragging === entry.path && "is-dragging",
                seen.added.has(entry.path) && "is-new",
              ].filter(Boolean).join(" ")}
              style={{ paddingLeft: 8 + depth * INDENT }}
              draggable={!folder && !touch}
              onDragStart={folder ? undefined : (event) => {
                writeLibraryDrag(event.dataTransfer, [entry.path]);
                setLibraryDragImage(event.dataTransfer, entry.name, 1);
                setDragging(entry.path);
              }}
              onDragEnd={folder ? undefined : endDrag}
              onContextMenu={(event) => {
                event.preventDefault();
                event.stopPropagation();
                openMenu(entry, event.clientX, event.clientY);
              }}
            >
              <button
                type="button"
                className={[
                  "tree-name",
                  folder && "folder-name",
                  activePath === entry.path && !folder && "is-active",
                ].filter(Boolean).join(" ")}
                data-path={entry.path}
                data-testid={folder ? undefined : `file-${entry.path}`}
                title={entry.path}
                aria-label={dirty && !folder ? `${entry.name}, unsaved` : entry.name}
                aria-current={activePath === entry.path && !folder ? "true" : undefined}
                aria-expanded={folder ? open : undefined}
                onClick={(event) => {
                  if (folder) toggleFolder(entry.path, event.detail > 0);
                  else {
                    void editor.openFile(entry.path);
                    if (touch && editor.narrow) editor.toggleSidebar();
                  }
                }}
                onKeyDown={(event) => onTreeKeyDown(event, entry)}
              >
                <span className={`tree-caret ${toggled === entry.path ? "is-toggled" : ""}`} aria-hidden="true">
                  {folder && <ChevronRightIcon size={12} />}
                </span>
                <TreeLabel name={entry.name} filter={filter} />
                {(dirty || tab) && (
                  <span className={`tree-mark ${dirty ? "is-dirty" : ""}`} title={dirty ? "Unsaved changes" : "Open"} />
                )}
              </button>
              <span className="tree-actions">
                {touch ? (
                  <button
                    type="button"
                    className="icon-button small"
                    aria-label={`Actions for ${kind}${entry.path}`}
                    aria-haspopup="menu"
                    onClick={(event) => {
                      const box = event.currentTarget.getBoundingClientRect();
                      openMenu(entry, box.left, box.bottom);
                    }}
                  >
                    ⋯
                  </button>
                ) : (<>
                <button type="button" className="icon-button small" title="Rename (F2)" aria-label={`Rename ${kind}${entry.path}`} onClick={() => void editor.renameEntry(entry.path)}><PencilIcon /></button>
                <button type="button" className="icon-button small" title="Delete (Del)" aria-label={`Delete ${kind}${entry.path}`} onClick={() => void editor.deleteEntry(entry.path)}><TrashIcon /></button>
                </>)}
              </span>
            </div>
            {open && (
              <ul
                className={`tree-list tree-group ${toggled === entry.path ? "is-opening" : ""}`}
              >
                {renderEntries(entry.path, depth + 1)}
                {!byParent.has(entry.path) && (
                  <li className="tree-none" style={{ paddingLeft: 24 + (depth + 1) * INDENT }}>Empty folder</li>
                )}
              </ul>
            )}
          </li>
        );
      });

  const files = entries.filter((entry) => entry.kind === "file");
  const found = filter ? files.filter(matches).length : files.length;
  const noResults = Boolean(filter) && !entries.some(matches);
  const unsavedPaths = new Set(
    (deleteFiles ?? [])
      .filter((file) => {
        const tab = editor.tabs.find((item) => item.path === file.path);
        return Boolean(tab && editor.isDirty(tab));
      })
      .map((file) => file.path),
  );

  return (
    <nav
      className="sidebar"
      aria-label="Chart files"
      onContextMenu={(event) => {
        if ((event.target as HTMLElement).closest(".tree-row")) return;
        event.preventDefault();
        setMenu({
          x: event.clientX,
          y: event.clientY,
          label: "File actions",
          kind: "empty",
        });
      }}
    >
      <span className="sr-only" aria-live="polite">{dragMessage}</span>
      <div className="sidebar-header">
        <span className="sidebar-title">
          Files
          {files.length > 0 && <span className="sidebar-count">{filter ? `${found} of ${files.length}` : files.length}</span>}
        </span>
        <span className="sidebar-actions">
          <button type="button" className="icon-button small" onClick={() => editor.setNewChartOpen(true)} aria-label="New chart" title="New chart"><FilePlusIcon /></button>
          <button
            type="button"
            className="icon-button small"
            aria-label="New folder"
            title="New folder"
            onClick={() => {
              const name = window.prompt("New folder name:", "charts");
              if (name) void editor.createEntry(name, "", true);
            }}
          >
            <FolderPlusIcon />
          </button>
          {editor.inDrive && (
            <button type="button" className="icon-button small" aria-label="Open from Google Drive…" title="Open from Google Drive…" onClick={() => editor.openFromDrive()}><FolderOpenIcon /></button>
          )}
          <button type="button" className="icon-button small" aria-label="Refresh file list" onClick={() => void editor.refreshTree()} title="Refresh"><RefreshIcon /></button>
        </span>
      </div>
      <div className="sidebar-search">
        <SearchIcon />
        <input
          type="search"
          aria-label="Filter files"
          value={query}
          placeholder="Filter files…"
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => {
            const buttons = treeButtons();
            const hit = buttons.find((button) => !button.classList.contains("folder-name"));
            if (event.key === "ArrowDown") buttons[0]?.focus();
            else if (event.key === "Enter" && filter) hit?.click();
            else if (event.key === "Escape" && query) setQuery("");
            else return;
            event.preventDefault();
            event.stopPropagation();
          }}
        />
        {query && (
          <button type="button" className="icon-button small" aria-label="Clear filter" title="Clear filter (Esc)" onClick={() => setQuery("")}>
            <CloseIcon />
          </button>
        )}
      </div>
      {entries.length === 0 ? (
        <div className="sidebar-empty">
          <h2>No chart files yet</h2>
          <p>Charts saved in {editor.inDrive ? "Google Drive" : localPlace("this folder")} show up here.</p>
          <button type="button" className="button primary" onClick={() => editor.setNewChartOpen(true)}>
            Create your first chart
          </button>
          <button type="button" className="button" onClick={() => editor.newTab(editor.tree?.sample)}>
            Open the sample
          </button>
        </div>
      ) : (
        <div
          className={`tree-area ${dragTarget === "" ? "is-drop-target" : ""}`}
          {...dropHandlers("")}
          onDragLeave={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragTarget(null);
          }}
        >
          <div
            className="tree-scroll"
            ref={listRef}
            onFocus={(event) => {
              const path = (event.target as HTMLElement).dataset.path;
              if (path === undefined) return;
              focusPath.current = path;
              syncTabStops();
            }}
          >
            {noResults ? (
              <div className="sidebar-empty">
                <p>No charts match “{query.trim()}”.</p>
                <button type="button" className="button" onClick={() => setQuery("")}>Clear filter</button>
              </div>
            ) : (
              <ul className="tree-list" aria-label="Folder contents">
                {renderEntries("", 0)}
              </ul>
            )}
          </div>
        </div>
      )}
      <FolderButton className="sidebar-footer" folder={editor.tree?.folder ?? ""} />

      {menu && (
        <ContextMenu
          x={menu.x}
          y={menu.y}
          label={menu.label}
          items={menuItems}
          onClose={() => setMenu(null)}
        />
      )}

      {renameFile && (
        <LibraryRenameDialog
          file={renameFile}
          testId="sidebar-rename-dialog"
          onClose={() => setRenameFile(null)}
          onRenamed={() => void editor.refreshTree(true)}
        />
      )}

      {deleteFiles && (
        <LibraryDeleteDialog
          files={deleteFiles}
          unsaved={unsavedPaths}
          testId="sidebar-delete-dialog"
          confirmTestId="sidebar-delete-confirm"
          onClose={() => setDeleteFiles(null)}
          onConfirm={confirmDelete}
        />
      )}

      {moveFile && (
        <Modal
          title="Move to folder"
          onClose={() => setMoveFile(null)}
          testId="sidebar-move-dialog"
        >
          <p className="muted">Move {moveFile.name} to:</p>
          <div className="folder-choices">
            <button
              type="button"
              className="button"
              onClick={() => void movePaths([moveFile.path], "")}
            >
              Library root
            </button>
            {folders.map((folder) => (
              <button
                key={folder.path}
                type="button"
                className="button"
                onClick={() => void movePaths([moveFile.path], folder.path)}
              >
                {folder.path}
              </button>
            ))}
          </div>
          <div className="modal-actions">
            <button type="button" className="button" onClick={() => setMoveFile(null)}>
              Cancel
            </button>
          </div>
        </Modal>
      )}
    </nav>
  );
}
