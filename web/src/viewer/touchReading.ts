/** Reading on a phone or tablet: swipe between songs, double-tap to zoom, keep the screen on. */
import { useEffect, useRef, type TouchEvent } from "react";

/** Swipes from this close to the screen edge belong to the system's back gesture. */
const EDGE = 24;
const SWIPE = 60;
const TAP_SLOP = 10;
const DOUBLE_TAP_MS = 300;

export function useReadingGestures({
  onSwipe,
  onDoubleTap,
}: {
  onSwipe: (step: 1 | -1) => void;
  onDoubleTap: (x: number, y: number) => void;
}) {
  const start = useRef<{ x: number; y: number; time: number } | null>(null);
  const tap = useRef<{ x: number; y: number; time: number } | null>(null);

  return {
    onTouchStart: (event: TouchEvent) => {
      const { clientX: x, clientY: y } = event.touches[0];
      // A second finger is a pinch: neither a swipe nor a tap.
      start.current = event.touches.length === 1 ? { x, y, time: event.timeStamp } : null;
    },
    onTouchCancel: () => {
      start.current = null;
    },
    onTouchEnd: (event: TouchEvent<HTMLElement>) => {
      const from = start.current;
      start.current = null;
      // A chord on the sheet is a button too, but swipes and double-taps work over it.
      if (!from || (event.target as HTMLElement).closest("button:not(.chord-spot)")) return;
      const { clientX: x, clientY: y } = event.changedTouches[0];
      const dx = x - from.x;
      const dy = y - from.y;
      if (Math.abs(dx) < TAP_SLOP && Math.abs(dy) < TAP_SLOP) {
        const last = tap.current;
        const double =
          last && event.timeStamp - last.time < DOUBLE_TAP_MS && Math.hypot(x - last.x, y - last.y) < 40;
        tap.current = double ? null : { x, y, time: event.timeStamp };
        if (double) {
          event.preventDefault(); // no click: the second tap does not open a chord
          onDoubleTap(x, y);
        }
        return;
      }
      const node = event.currentTarget;
      if (Math.abs(dx) < SWIPE || Math.abs(dx) < 2 * Math.abs(dy)) return;
      if (from.x < EDGE || from.x > window.innerWidth - EDGE) return;
      // Zoomed in, sideways means panning; with text selected, dragging a handle.
      if (node.scrollWidth > node.clientWidth + 1 || (window.visualViewport?.scale ?? 1) > 1.01) return;
      if (window.getSelection()?.isCollapsed === false) return;
      onSwipe(dx < 0 ? 1 : -1);
    },
  };
}

/** The screen stays on while a sheet is open. Needs https or localhost; elsewhere nothing happens. */
export function useWakeLock(wanted: boolean) {
  useEffect(() => {
    if (!wanted || !navigator.wakeLock) return;
    let alive = true;
    let lock: WakeLockSentinel | undefined;
    // The browser drops the lock whenever the page is hidden.
    const request = () => {
      if (document.visibilityState !== "visible") return;
      navigator.wakeLock.request("screen").then(
        (next) => {
          if (alive) lock = next;
          else void next.release();
        },
        () => {},
      );
    };
    request();
    document.addEventListener("visibilitychange", request);
    return () => {
      alive = false;
      document.removeEventListener("visibilitychange", request);
      void lock?.release().catch(() => {});
    };
  }, [wanted]);
}
