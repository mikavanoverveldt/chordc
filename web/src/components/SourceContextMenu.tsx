import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useEditor } from "../app/store";
import { useBackClose } from "../lib/backClose";
import { readsGerman } from "../lib/frontmatter";
import { INSERT_GROUPS } from "../lib/featureInserts";
import { conversionOffers } from "../lib/degrees";
import { OPEN_OUTLINE } from "../lib/outline";
import { openCommandPalette } from "./CommandPalette";
import { ChevronRightIcon, CloseIcon } from "./icons";
import { exitGhost, menuKeys } from "./overlay";

type Props = {
  x: number;
  y: number;
  onClose: () => void;
};

function InsertGroups({ role, onPick }: { role?: "menuitem"; onPick: (text: string) => void }) {
  return INSERT_GROUPS.map((group) => (
    <section key={group.id} className="insert-menu-group">
      <h4>{group.label}</h4>
      {group.items.map((item) => (
        <button
          key={item.id}
          type="button"
          role={role}
          className="insert-menu-item"
          data-feature={item.feature}
          data-testid={`insert-${item.id}`}
          title={`${item.description} — writes ${JSON.stringify(item.text)}`}
          onClick={() => onPick(item.text)}
        >
          <span>{item.label}</span>
          <code>{item.text.trimEnd() || "␣"}</code>
        </button>
      ))}
    </section>
  ));
}

/** "Numbers to chords" and back, offered only when the selection has something to convert. */
function Conversions({ role, className, onDone }: { role?: "menuitem"; className: string; onDone: () => void }) {
  const editor = useEditor();
  const [offers] = useState(() =>
    conversionOffers(editor.editorRef.current, readsGerman(editor.effective), editor.toast),
  );
  return offers.map(({ label, run }) => (
    <button
      key={label}
      type="button"
      role={role}
      className={className}
      onClick={() => {
        run();
        onDone();
      }}
    >
      {label}
    </button>
  ));
}

/** Touch: the insert list as a sheet over the editor, which keeps focus and so the keyboard. */
export function InsertSheet({ onClose }: { onClose: () => void }) {
  useBackClose(true, onClose);
  const editor = useEditor();
  return (
    <div
      className="insert-sheet"
      role="dialog"
      aria-label="Insert"
      onPointerDown={(event) => event.preventDefault()}
      onMouseDown={(event) => event.preventDefault()}
    >
      <div className="insert-sheet-head">
        <h3>Insert</h3>
        <button
          type="button"
          className="button insert-sheet-link"
          onClick={() => {
            onClose();
            window.dispatchEvent(new Event(OPEN_OUTLINE));
          }}
        >
          Sections
        </button>
        <button
          type="button"
          className="button insert-sheet-link"
          onClick={() => {
            onClose();
            openCommandPalette();
          }}
        >
          All commands
        </button>
        <button type="button" className="button" aria-label="Close insert list" onClick={onClose}>
          <CloseIcon />
        </button>
      </div>
      <div className="insert-sheet-list">
        <Conversions className="insert-menu-item" onDone={onClose} />
        <InsertGroups
          onPick={(text) => {
            editor.insertText(text);
            onClose();
          }}
        />
      </div>
    </div>
  );
}

/** Right-click actions for the source pane; the Insert submenu replaces the old toolbar. */
export function SourceContextMenu({ x, y, onClose }: Props) {
  const editor = useEditor();
  const ref = useRef<HTMLDivElement | null>(null);
  const [insertOpen, setInsertOpen] = useState(false);
  const submenuRef = useRef<HTMLDivElement | null>(null);
  const openLeft = x > window.innerWidth / 2;
  const setRef = useCallback((node: HTMLDivElement | null) => {
    ref.current = node;
    return exitGhost(node);
  }, []);
  const insertButton = () => ref.current?.querySelector<HTMLElement>('[aria-haspopup="menu"]');

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    insertButton()?.focus();
    return () => previous?.focus?.();
  }, []);

  // Keep the menu, and the submenu beside it, inside the window.
  useLayoutEffect(() => {
    const menu = ref.current;
    if (!menu) return;
    const fit = (at: number, size: number, room: number) =>
      Math.max(8, Math.min(at, room - size - 8));
    const flipY = y + menu.offsetHeight > window.innerHeight - 8;
    menu.style.left = `${fit(x, menu.offsetWidth, window.innerWidth)}px`;
    menu.style.top = `${fit(flipY ? y - menu.offsetHeight : y, menu.offsetHeight, window.innerHeight)}px`;
    menu.style.transformOrigin = `${flipY ? "bottom" : "top"} left`;
    const sub = submenuRef.current;
    if (!sub || getComputedStyle(sub).position !== "absolute") return;
    const box = menu.getBoundingClientRect();
    const top = fit(menu.offsetTop, sub.offsetHeight, window.innerHeight);
    sub.style.maxWidth = `${(openLeft ? box.left : window.innerWidth - box.right) - 8}px`;
    sub.style.top = `${top - menu.offsetTop - 1}px`;
  }, [x, y, insertOpen, openLeft]);

  useEffect(() => {
    const onPointerDown = (event: PointerEvent) => {
      if (!ref.current?.contains(event.target as Node)) onClose();
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" && event.key !== "Tab") return;
      event.preventDefault();
      // Escape backs out one level at a time.
      if (event.key === "Escape" && submenuRef.current?.contains(document.activeElement)) {
        setInsertOpen(false);
        insertButton()?.focus();
      } else onClose();
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [onClose]);

  const openWithKeys = () => {
    setInsertOpen(true);
    // The submenu exists after the next render.
    requestAnimationFrame(() => submenuRef.current?.querySelector("button")?.focus());
  };

  const scope = editor.editorRef.current?.hasSelectedLines() ? "selection" : "chart";

  const insert = (text: string) => {
    editor.insertText(text);
    editor.editorRef.current?.focus();
    onClose();
  };

  return (
    <div
      ref={setRef}
      className="source-context-menu"
      role="menu"
      aria-label="Source actions"
      data-testid="source-context-menu"
      onContextMenu={(event) => event.preventDefault()}
      onKeyDown={(event) => {
        const inside = submenuRef.current?.contains(event.target as Node);
        const onInsert = (event.target as Element).matches('[aria-haspopup="menu"]');
        if (onInsert && event.key === "ArrowRight") openWithKeys();
        else if (inside && event.key === "ArrowLeft") {
          setInsertOpen(false);
          insertButton()?.focus();
        } else menuKeys(event);
      }}
    >
      <Conversions role="menuitem" className="more-menu-item" onDone={onClose} />
      <button
        type="button"
        role="menuitem"
        className="more-menu-item"
        aria-haspopup="menu"
        aria-expanded={insertOpen}
        // detail 0: activated with Enter or Space.
        onClick={(event) => (event.detail ? setInsertOpen(true) : openWithKeys())}
        onMouseEnter={() => setInsertOpen(true)}
        data-testid="context-insert"
      >
        Insert <ChevronRightIcon size={12} />
      </button>
      {insertOpen && (
        <div
          ref={submenuRef}
          className={`source-context-submenu ${openLeft ? "is-left" : ""}`}
          role="menu"
          aria-label="Insert"
        >
          <InsertGroups role="menuitem" onPick={insert} />
        </div>
      )}
      <button
        type="button"
        role="menuitem"
        className="more-menu-item"
        onMouseEnter={() => setInsertOpen(false)}
        onClick={() => {
          onClose();
          window.dispatchEvent(new Event(OPEN_OUTLINE));
        }}
      >
        Sections… <span className="menu-hint" aria-hidden="true">Ctrl+Shift+O</span>
      </button>
      <button
        type="button"
        role="menuitem"
        className="more-menu-item"
        data-testid="context-format"
        onMouseEnter={() => setInsertOpen(false)}
        onClick={() => {
          onClose();
          editor.editorRef.current?.formatSource();
        }}
      >
        Format source
      </button>
      <div className="more-menu-divider" role="separator" />
      <button
        type="button"
        role="menuitem"
        className="more-menu-item"
        data-testid="context-hear"
        onMouseEnter={() => setInsertOpen(false)}
        onClick={() => {
          onClose();
          editor.editorRef.current?.hearChord();
        }}
      >
        Hear chord <span className="menu-hint" aria-hidden="true">Alt+Enter</span>
      </button>
      <button
        type="button"
        role="menuitem"
        className="more-menu-item"
        aria-keyshortcuts="F2"
        onMouseEnter={() => setInsertOpen(false)}
        onClick={() => {
          onClose();
          editor.editorRef.current?.renameChord();
        }}
      >
        Rename chord <span className="menu-hint" aria-hidden="true">F2</span>
      </button>
      {([["up", 1, "\u2191"], ["down", -1, "\u2193"]] as const).map(([way, semitones, arrow]) => (
        <button
          key={way}
          type="button"
          role="menuitem"
          className="more-menu-item"
          title={`${way === "up" ? "Raise" : "Lower"} the chords by a semitone`}
          onMouseEnter={() => setInsertOpen(false)}
          onClick={() => {
            editor.editorRef.current?.transpose(semitones);
            editor.editorRef.current?.focus();
            onClose();
          }}
        >
          Transpose {scope} {way}
          <span className="menu-hint" aria-hidden="true">
            Ctrl+Alt+{arrow}
          </span>
        </button>
      ))}
      <div className="more-menu-divider" role="separator" />
      <button
        type="button"
        role="menuitem"
        className="more-menu-item"
        onMouseEnter={() => setInsertOpen(false)}
        onClick={() => {
          onClose();
          openCommandPalette();
        }}
      >
        Command palette <span className="menu-hint" aria-hidden="true">F1</span>
      </button>
    </div>
  );
}
