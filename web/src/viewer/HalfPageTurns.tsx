/**
 * Half-page turns: at the foot of a page, a turn first lays the top of the next page over the
 * upper half of the screen, above a divider, and a second turn completes it.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { useViewOption, type ViewContext } from "./viewOptions";

/** A touch that moves or lasts longer than this is not a tap. */
const TAP_SLOP = 10;
const TAP_MS = 500;

type Half = {
  page: number;
  /** The next page as drawn, and where it goes: its own column, down to the middle of this page. */
  drawn: HTMLCanvasElement;
  left: number;
  width: number;
  height: number;
  pad: number;
  cut: number;
  /** The view it was made for; scrolling, zooming or resizing drops it. */
  seen: string;
};

const viewOf = (node: HTMLElement) =>
  [node.scrollTop, node.scrollLeft, node.scrollWidth, node.scrollHeight, node.clientWidth, node.clientHeight].join();

const pagesOf = (node: HTMLElement) => Array.from(node.querySelectorAll<HTMLElement>(".sheet-page"));

export function HalfPageTurns({ path, scroller, song }: ViewContext) {
  const [on] = useViewOption("halfturns", false);
  const [half, setHalf] = useState<Half | null>(null);
  const pending = useRef<Half | null>(null);
  const show = useCallback((next: Half | null) => {
    pending.current = next;
    setHalf(next);
  }, []);

  useEffect(() => show(null), [on, path, song.pdf, show]);

  /** True if this turn was ours; otherwise the viewer turns as it always does. */
  const turn = useCallback(
    (direction: 1 | -1) => {
      const node = scroller.current;
      if (!node) return false;
      const pages = pagesOf(node);
      const tops = pages.map((page) => page.offsetTop - pages[0].offsetTop);
      const waiting = pending.current;
      if (waiting) {
        show(null);
        // Back takes the half turn back; forward completes it.
        if (direction > 0) node.scrollTop = tops[waiting.page];
        return true;
      }
      if (direction < 0 || pages.length < 2) return false;
      const from = node.scrollTop;
      let current = 0;
      while (current + 1 < pages.length && tops[current + 1] <= from + 4) current++;
      const next = pages[current + 1];
      const desk = node.getBoundingClientRect();
      // Nothing to turn to, or all of it is in sight already.
      if (!next || next.getBoundingClientRect().bottom <= desk.bottom + 4) return false;
      const pad = parseFloat(getComputedStyle(node).paddingTop) || 0;
      // A page taller than the screen is read down to its foot first, not past it.
      const foot = tops[current] + pages[current].offsetHeight + 2 * pad - node.clientHeight;
      if (from < foot - 4) {
        node.scrollTop = Math.min(foot, from + node.clientHeight * 0.85);
        return true;
      }
      const drawn = next.querySelector("canvas");
      if (!drawn) return false;
      const page = pages[current].getBoundingClientRect();
      const box = next.getBoundingClientRect();
      show({
        page: current + 1,
        drawn,
        left: box.left - desk.left,
        width: box.width,
        height: box.height,
        pad,
        cut: (Math.max(page.top, desk.top) + Math.min(page.bottom, desk.bottom)) / 2 - desk.top,
        seen: viewOf(node),
      });
      return true;
    },
    [scroller, show],
  );

  // Keys and pedals. On the document: after lists and menus have had theirs, before the viewer.
  useEffect(() => {
    if (!on) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
      const target = event.target as HTMLElement;
      if (document.querySelector('[role="menu"], [role="dialog"], dialog[open]')) return;
      if (target.closest?.("input, textarea, select, [contenteditable='true']")) return;
      const { key, shiftKey } = event;
      if (key === " " && target.closest?.("button")) return;
      const forward = ["PageDown", "ArrowRight", "ArrowDown"].includes(key) || (key === " " && !shiftKey);
      const back = !forward && ["PageUp", "ArrowLeft", "ArrowUp", " "].includes(key);
      if ((forward || back) && turn(forward ? 1 : -1)) event.preventDefault();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [on, turn]);

  // A tap in the outer thirds turns; the middle keeps double-tap to zoom.
  useEffect(() => {
    const node = scroller.current;
    if (!on || !node) return;
    let start: { x: number; y: number; time: number } | null = null;
    const down = (event: TouchEvent) => {
      const { clientX: x, clientY: y } = event.touches[0];
      start = event.touches.length === 1 ? { x, y, time: event.timeStamp } : null;
    };
    const up = (event: TouchEvent) => {
      const from = start;
      start = null;
      if (!from || event.timeStamp - from.time > TAP_MS || (event.target as Element).closest("button")) return;
      const { clientX: x, clientY: y } = event.changedTouches[0];
      if (Math.abs(x - from.x) >= TAP_SLOP || Math.abs(y - from.y) >= TAP_SLOP) return;
      const pages = pagesOf(node);
      if (pages.length < 2 || window.getSelection()?.isCollapsed === false) return;
      const box = node.getBoundingClientRect();
      const across = (x - box.left) / box.width;
      if (across > 1 / 3 && across < 2 / 3) return;
      const direction = across < 0.5 ? -1 : 1;
      // Neither a click nor half of a double tap.
      event.preventDefault();
      event.stopPropagation();
      if (turn(direction)) return;
      // The other turns are the viewer's: ask for them as a pedal would.
      window.dispatchEvent(new KeyboardEvent("keydown", { key: direction > 0 ? "PageDown" : "PageUp", cancelable: true }));
    };
    node.addEventListener("touchstart", down, { passive: true });
    node.addEventListener("touchend", up);
    return () => {
      node.removeEventListener("touchstart", down);
      node.removeEventListener("touchend", up);
    };
  }, [on, scroller, turn]);

  useEffect(() => {
    const node = scroller.current;
    if (!half || !node) return;
    const check = () => {
      if (viewOf(node) !== half.seen) show(null);
    };
    const observer = new ResizeObserver(check);
    observer.observe(node);
    const pages = node.firstElementChild;
    if (pages) observer.observe(pages);
    node.addEventListener("scroll", check);
    return () => {
      observer.disconnect();
      node.removeEventListener("scroll", check);
    };
  }, [half, scroller, show]);

  const copy = useCallback(
    (canvas: HTMLCanvasElement | null) => {
      if (!canvas || !half) return;
      canvas.width = half.drawn.width;
      canvas.height = half.drawn.height;
      canvas.getContext("2d")?.drawImage(half.drawn, 0, 0);
    },
    [half],
  );

  if (!on) return null;
  return (
    <>
      <span className="sr-only" role="status">
        {half ? `Top of page ${half.page + 1} above the foot of page ${half.page}` : ""}
      </span>
      {half && (
        <div className="half-turn" aria-hidden="true">
          <div className="half-turn-top" style={{ left: half.left, width: half.width, height: half.cut }}>
            <canvas
              ref={copy}
              style={{ top: half.pad, width: half.width, height: half.height }}
            />
          </div>
        </div>
      )}
    </>
  );
}
