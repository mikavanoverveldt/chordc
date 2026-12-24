import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useEditor } from "../app/store";
import { useBackClose } from "../lib/backClose";
import { INSERT_GROUPS } from "../lib/featureInserts";
import { makeRepeat, unrollRepeat } from "../lib/makeRepeat";
import type { EditorHandle } from "../editor/types";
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

const REPEAT_ACTIONS = [
  { id: "make-repeat", label: "Make repeat", hint: "( ) xN", edit: makeRepeat },
  { id: "unroll-repeat", label: "Unroll repeat", hint: "write out", edit: unrollRepeat },
];

/** The repeat actions that would change something at the current selection. */
function repeatActions(handle: EditorHandle | null) {
  if (!handle) return [];
  const source = handle.getValue();
  const { from, to } = handle.getSelection();
  return REPEAT_ACTIONS.flatMap(({ edit, ...action }) => {
    const change = edit(source, from, to);
    if (!change) return [];
    return [{ ...action, run: () => handle.replaceRange(change.from, change.to, change.insert) }];
  });
}

/** Touch: the insert list as a sheet over the editor, which keeps focus and so the keyboard. */
export function InsertSheet({ onClose }: { onClose: () => void }) {
  useBackClose(true, onClose);
  const editor = useEditor();
  const actions = repeatActions(editor.editorRef.current);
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
        <button type="button" className="button" aria-label="Close insert list" onClick={onClose}>
          <CloseIcon />
        </button>
      </div>
      <div className="insert-sheet-list">
        {actions.length > 0 && (
          <section className="insert-menu-group">
            <h4>Selection</h4>
            {actions.map((action) => (
              <button
                key={action.id}
                type="button"
                className="insert-menu-item"
                data-testid={action.id}
                onClick={() => {
                  action.run();
                  onClose();
                }}
              >
                <span>{action.label}</span>
                <code>{action.hint}</code>
              </button>
            ))}
          </section>
        )}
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
  const [actions] = useState(() => repeatActions(editor.editorRef.current));
  const openLeft = x > window.innerWidth / 2;
  const setRef = useCallback((node: HTMLDivElement | null) => {
    ref.current = node;
    return exitGhost(node);
  }, []);
  const insertButton = () => ref.current?.querySelector<HTMLElement>('[aria-haspopup="menu"]');

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    ref.current?.querySelector("button")?.focus();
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
        if (event.target === insertButton() && event.key === "ArrowRight") openWithKeys();
        else if (inside && event.key === "ArrowLeft") {
          setInsertOpen(false);
          insertButton()?.focus();
        } else menuKeys(event);
      }}
    >
      {actions.map((action) => (
        <button
          key={action.id}
          type="button"
          role="menuitem"
          className="more-menu-item"
          data-testid={action.id}
          onMouseEnter={() => setInsertOpen(false)}
          onClick={() => {
            action.run();
            editor.editorRef.current?.focus();
            onClose();
          }}
        >
          {action.label}
        </button>
      ))}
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
    </div>
  );
}
