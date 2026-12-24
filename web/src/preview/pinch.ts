/** Two-finger zoom on one scroller; the rest of the page keeps the browser's own pinch. */

/** A point in CSS pixels from the scroller's top left corner. */
export type Point = { x: number; y: number };

export type PinchHandlers = {
  start?: (centre: Point) => void;
  /** `scale` is relative to the start of the gesture; `centre` follows the fingers. */
  move: (scale: number, centre: Point) => void;
  /** The fingers lifted: redraw at this scale. */
  commit: (scale: number, centre: Point) => void;
};

/** Finger distance and midpoint, relative to the given origin. */
export function pinchOf(a: Point, b: Point, origin: Point = { x: 0, y: 0 }) {
  return {
    distance: Math.hypot(a.x - b.x, a.y - b.y),
    centre: { x: (a.x + b.x) / 2 - origin.x, y: (a.y + b.y) / 2 - origin.y },
  };
}

/** Attach to a scroll element; returns the detach function. */
export function attachPinch(scroller: HTMLElement, handlers: PinchHandlers): () => void {
  let gesture: { distance: number; scale: number; centre: Point } | null = null;
  const previousAction = scroller.style.touchAction;
  // One finger still scrolls; two fingers are ours.
  scroller.style.touchAction = "pan-x pan-y";

  const read = (event: TouchEvent) => {
    const [a, b] = [event.touches[0]!, event.touches[1]!];
    const box = scroller.getBoundingClientRect();
    return pinchOf(
      { x: a.clientX, y: a.clientY },
      { x: b.clientX, y: b.clientY },
      { x: box.left, y: box.top },
    );
  };
  const onStart = (event: TouchEvent) => {
    if (event.touches.length !== 2 || gesture) return;
    const { distance, centre } = read(event);
    if (distance <= 0) return;
    gesture = { distance, scale: 1, centre };
    handlers.start?.(centre);
  };
  const onMove = (event: TouchEvent) => {
    if (!gesture || event.touches.length < 2) return;
    if (event.cancelable) event.preventDefault();
    const { distance, centre } = read(event);
    gesture.scale = distance / gesture.distance;
    gesture.centre = centre;
    handlers.move(gesture.scale, centre);
  };
  const onEnd = (event: TouchEvent) => {
    if (!gesture || event.touches.length >= 2) return;
    const { scale, centre } = gesture;
    gesture = null;
    handlers.commit(scale, centre);
  };

  scroller.addEventListener("touchstart", onStart, { passive: true });
  scroller.addEventListener("touchmove", onMove, { passive: false });
  scroller.addEventListener("touchend", onEnd);
  scroller.addEventListener("touchcancel", onEnd);
  return () => {
    scroller.style.touchAction = previousAction;
    scroller.removeEventListener("touchstart", onStart);
    scroller.removeEventListener("touchmove", onMove);
    scroller.removeEventListener("touchend", onEnd);
    scroller.removeEventListener("touchcancel", onEnd);
  };
}
