import { Fragment, useCallback, useEffect, useLayoutEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { useBackClose } from "../lib/backClose";
import { useTouch } from "../lib/touch";
import { exitGhost, menuKeys } from "./overlay";

export type ContextMenuItem = {
  id: string;
  label: string;
  disabled?: boolean;
  title?: string;
  /** Registry command id, so the same affordance stays palette-reachable. */
  command?: string;
  run: () => void;
};

/** Keys the lists already act on, shown beside the matching item. */
const HINTS: Record<string, string> = { open: "Enter", up: "Alt+↑", down: "Alt+↓" };

/** A rule sets opening apart from editing, and deleting apart from both. */
const startsGroup = (id: string, previous?: string) =>
  previous === "open" || id.startsWith("delete");

/**
 * Shared context menu for library rows and tree entries. It opens away from
 * the screen edges, is fully keyboard operable and returns focus to the
 * element that opened it.
 */
export function ContextMenu({
  x,
  y,
  label,
  items,
  onClose,
}: {
  x: number;
  y: number;
  label: string;
  items: ContextMenuItem[];
  onClose: () => void;
}) {
  const ref = useRef<HTMLDivElement | null>(null);
  const touch = useTouch();
  // A long-press opens the menu under the finger: its release is not a choice.
  const pressed = useRef(false);
  useBackClose(true, onClose);
  const setRef = useCallback((node: HTMLDivElement | null) => {
    ref.current = node;
    return exitGhost(node);
  }, []);

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    ref.current?.querySelector<HTMLElement>('[role="menuitem"]:not(:disabled)')?.focus();
    return () => previous?.focus?.();
  }, []);

  useLayoutEffect(() => {
    const node = ref.current;
    // On a phone it is a bottom sheet, placed by CSS.
    if (!node || window.matchMedia?.("(pointer: coarse) and (max-width: 720px)").matches) return;
    // offset sizes ignore the entry scale. Flip to the other side of the pointer
    // rather than sliding under it, and grow from the corner that touches it.
    const { offsetWidth: width, offsetHeight: height } = node;
    const flipX = x + width > window.innerWidth - 8;
    const flipY = y + height > window.innerHeight - 8;
    node.style.left = `${Math.max(8, flipX ? x - width : x)}px`;
    node.style.top = `${Math.max(8, flipY ? y - height : y)}px`;
    node.style.transformOrigin = `${flipY ? "bottom" : "top"} ${flipX ? "right" : "left"}`;
  }, [x, y, items.length]);

  useEffect(() => {
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Element;
      // The scrim closes on click, so the tap cannot reach what is under it.
      if (!ref.current?.contains(target) && !target.matches(".menu-scrim")) onClose();
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" || event.key === "Tab") {
        event.preventDefault();
        onClose();
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [onClose]);

  const menu = (
    <>
    {touch && <div className="menu-scrim" aria-hidden="true"
      onPointerDown={() => { pressed.current = true; }}
      onClick={() => { if (pressed.current) onClose(); }}
      // Events climb the React tree: the list's own menu must not open.
      onContextMenu={(event) => { event.preventDefault(); event.stopPropagation(); }}
    />}
    <div
      ref={setRef}
      className="source-context-menu library-context-menu"
      role="menu"
      aria-label={label}
      data-testid="library-context-menu"
      onKeyDown={menuKeys}
      onContextMenu={(event) => event.preventDefault()}
      onPointerDown={() => { pressed.current = true; }}
      onClickCapture={(event) => {
        // detail 0: activated from a keyboard or by a screen reader.
        if (touch && event.detail && !pressed.current) event.stopPropagation();
      }}
    >
      {items.map((item, index) => (
        <Fragment key={item.id}>
          {index > 0 && startsGroup(item.id, items[index - 1].id) && (
            <div className="more-menu-divider" role="separator" />
          )}
          <button
            type="button"
            role="menuitem"
            className={`more-menu-item ${item.id.startsWith("delete") ? "is-danger" : ""}`}
            disabled={item.disabled}
            title={item.title}
            data-command={item.command}
            data-testid={`library-menu-${item.id}`}
            onClick={() => {
              onClose();
              item.run();
            }}
          >
            {item.label}
            {HINTS[item.id] && (
              <span className="menu-hint" aria-hidden="true">
                {HINTS[item.id]}
              </span>
            )}
          </button>
        </Fragment>
      ))}
    </div>
    </>
  );
  // The sidebar is its own layer: inside it the sheet would sit under the top bar.
  return touch ? createPortal(menu, document.body) : menu;
}
