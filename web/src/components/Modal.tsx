import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useBackClose } from "../lib/backClose";
import { CloseIcon } from "./icons";
import { exitGhost } from "./overlay";

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function Modal({
  title,
  onClose,
  children,
  wide = false,
  testId,
  feature,
  initialFocus,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
  testId?: string;
  /** FRONTEND_MANUAL feature IDs this dialog covers (space-separated). */
  feature?: string;
  /** CSS selector for the control that receives focus when the dialog opens. */
  initialFocus?: string;
}) {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const returnFocus = useRef<HTMLElement | null>(null);

  useBackClose(true, onClose);

  useEffect(() => {
    returnFocus.current = document.activeElement as HTMLElement | null;
    const node = dialogRef.current;
    // The close button only when the body has nothing to act on.
    const first = initialFocus
      ? node?.querySelector<HTMLElement>(initialFocus)
      : (node?.querySelector(".modal-body")?.querySelector<HTMLElement>(FOCUSABLE) ??
        node?.querySelector<HTMLElement>(FOCUSABLE));
    first?.focus();
    return () => returnFocus.current?.focus?.();
  }, [initialFocus]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      // With two dialogs open, keys belong to the one on top.
      const open = document.querySelectorAll(".modal-backdrop:not([data-closing])");
      if (open[open.length - 1] !== dialogRef.current?.parentElement) return;
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== "Tab" || !dialogRef.current) return;
      const items = Array.from(
        dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE),
      );
      if (!items.length) return;
      const first = items[0];
      const last = items[items.length - 1];
      const outside = !dialogRef.current.contains(document.activeElement);
      if (event.shiftKey && (outside || document.activeElement === first)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (outside || document.activeElement === last)) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKey, true);
    return () => document.removeEventListener("keydown", onKey, true);
  }, [onClose]);

  return createPortal(
    <div
      ref={exitGhost}
      className="modal-backdrop"
      onMouseDown={(event) => {
        if (event.target !== event.currentTarget) return;
        // Otherwise the click moves focus to <body> after it was returned.
        event.preventDefault();
        onClose();
      }}
    >
      <div
        ref={dialogRef}
        className={`modal ${wide ? "modal-wide" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="modal-title"
        data-testid={testId}
        data-feature={feature}
      >
        <header className="modal-header">
          <h2 id="modal-title">{title}</h2>
          <button type="button" className="icon-button" aria-label="Close dialog" onClick={onClose}>
            <CloseIcon />
          </button>
        </header>
        <div className="modal-body">{children}</div>
      </div>
    </div>,
    document.body,
  );
}
