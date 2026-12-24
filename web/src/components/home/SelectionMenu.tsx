import { useEffect, useRef } from "react";
import { exitGhost } from "../overlay";

/** A selection-bar button with the places the selected charts can go. */
export function SelectionMenu({
  label,
  testId,
  open,
  onOpen,
  items,
  create,
}: {
  label: string;
  testId: string;
  open: boolean;
  onOpen: (open: boolean) => void;
  items: { key: string; label: string; run: () => void }[];
  create: { label: string; run: () => void };
}) {
  const ref = useRef<HTMLDivElement | null>(null);
  const close = useRef(onOpen);
  close.current = onOpen;

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!ref.current?.contains(event.target as Node)) close.current(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") close.current(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <div className="more-menu home-move-wrap" ref={ref}>
      <button
        type="button"
        className="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => onOpen(!open)}
        data-testid={testId}
      >
        {label}
      </button>
      {open && (
        <div ref={exitGhost} className="more-menu-panel home-move-menu" role="menu" aria-label={label}>
          {items.map((item) => (
            <button key={item.key} type="button" role="menuitem" className="more-menu-item" onClick={item.run}>
              {item.label}
            </button>
          ))}
          {items.length > 0 && <div className="more-menu-divider" aria-hidden="true" />}
          <button type="button" role="menuitem" className="more-menu-item" onClick={create.run}>
            {create.label}
          </button>
        </div>
      )}
    </div>
  );
}
