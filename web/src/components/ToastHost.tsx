import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type TouchEvent } from "react";
import { useEditor } from "../app/store";
import type { Toast } from "../app/types";
import { isTouch, useTouch } from "../lib/touch";
import { pendingUpdate, watchUpdate } from "../lib/update";
import { AlertIcon, CheckIcon, CloseIcon } from "./icons";
import { reducedMotion } from "./overlay";
import { UpdatePrompt } from "./UpdatePrompt";

function ToastIcon({ kind }: { kind: Toast["kind"] }) {
  if (kind === "warn" || kind === "error") return <AlertIcon className="toast-icon" />;
  return kind === "success" ? <CheckIcon className="toast-icon" /> : null;
}

function ToastItem({ toast, paused }: { toast: Toast; paused: boolean }) {
  const { dismissToast } = useEditor();
  // Shorter on a phone, where a toast sits over the controls.
  const [life] = useState(() => (isTouch()
    ? toast.action || toast.kind === "error" ? 6000 : 3000
    : toast.action ? 8000 : 4500));
  const remaining = useRef(life);
  const swipe = useRef<{ x: number; y: number } | null>(null);
  const touch = useTouch();

  useEffect(() => {
    if (paused || toast.leaving) return;
    const started = Date.now();
    const timer = window.setTimeout(() => dismissToast(toast.id), remaining.current);
    return () => {
      window.clearTimeout(timer);
      remaining.current = Math.max(0, remaining.current - (Date.now() - started));
    };
  }, [dismissToast, paused, toast.id, toast.leaving]);

  return (
    <div
      className={`toast toast-${toast.kind} ${toast.leaving ? "is-leaving" : ""}`}
      role="status"
      {...(touch && {
        onTouchStart: (event: TouchEvent) => {
          swipe.current = { x: event.touches[0].clientX, y: event.touches[0].clientY };
        },
        // Flick it up or to either side to be rid of it.
        onTouchEnd: (event: TouchEvent) => {
          const from = swipe.current;
          const to = event.changedTouches[0];
          if (from && (Math.abs(to.clientX - from.x) > 40 || from.y - to.clientY > 24)) dismissToast(toast.id);
        },
      })}
    >
      <ToastIcon kind={toast.kind} />
      <span>{toast.message}</span>
      {toast.action && (
        <button
          type="button"
          className="toast-action"
          onClick={() => {
            if (toast.leaving) return;
            toast.action?.run();
            dismissToast(toast.id);
          }}
        >
          {toast.action.label}
        </button>
      )}
      <button
        type="button"
        className="toast-close"
        aria-label="Dismiss notification"
        onClick={() => dismissToast(toast.id)}
      >
        <CloseIcon />
      </button>
    </div>
  );
}

/** `offerUpdate` is off over a song being played. */
export function ToastHost({ offerUpdate = false }: { offerUpdate?: boolean }) {
  const { toasts } = useEditor();
  const update = useSyncExternalStore(watchUpdate, pendingUpdate);
  const reload = offerUpdate ? update : null;
  const count = toasts.length + (reload ? 1 : 0);
  // A tap fakes a hover that would hold the toasts open.
  const touch = useTouch();
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const host = useRef<HTMLDivElement | null>(null);
  const tops = useRef(new Map<Element, number>());

  // When the stack changes, slide the toasts that moved from where they were.
  useLayoutEffect(() => {
    const still = reducedMotion();
    const next = new Map<Element, number>();
    for (const node of Array.from(host.current?.children ?? []) as HTMLElement[]) {
      next.set(node, node.offsetTop + (host.current?.offsetTop ?? 0));
      const from = tops.current.get(node);
      const delta = from === undefined ? 0 : from - next.get(node)!;
      if (delta && !still) {
        node.animate?.(
          [{ transform: `translateY(${delta}px)` }, { transform: "none" }],
          { duration: 200, easing: "cubic-bezier(0.23, 1, 0.32, 1)", composite: "add" },
        );
      }
    }
    tops.current = next;
    // A dismissed toast takes its hover and focus with it, without any leave event.
    if (!count) {
      setHovered(false);
      setFocused(false);
    }
  }, [count]);

  return (
    <div
      ref={host}
      className="toast-host"
      aria-live="polite"
      aria-atomic="false"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setFocused(false);
      }}
    >
      {toasts.map((toast) => (
        <ToastItem key={toast.id} toast={toast} paused={!touch && (hovered || focused)} />
      ))}
      {reload && <UpdatePrompt onReload={reload} />}
    </div>
  );
}
