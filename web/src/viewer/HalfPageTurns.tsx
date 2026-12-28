/**
 * Half-page turns: at the foot of a page, a turn first lays the top of the next page over the
 * upper half of the screen, above a divider, and a second turn completes it. With two pages
 * side by side, the next pair is laid over this one the same way.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { OPEN_OVERLAY, useViewOption, type ViewContext } from "./viewOptions";

/** A touch that moves or lasts longer than this is not a tap. */
const TAP_SLOP = 10;
const TAP_MS = 500;

const JUMP = "chordc:jump";
/** Say so when going to a named place on the sheet: it may not scroll, and a half turn must not stay over it. */
export const jumped = () => void window.dispatchEvent(new Event(JUMP));

type Half = {
  /** The row the second turn goes to, and the number of pages before it. */
  row: number;
  page: number;
  /** The next pages as drawn, and where they go: their columns, down to the middle of this page. */
  next: { drawn: HTMLCanvasElement; left: number; width: number; height: number }[];
  /** Where the sheet starts under the desk's top edge: stage lock leaves a strip there. */
  top: number;
  pad: number;
  cut: number;
  /** The view it was made for; scrolling, zooming or resizing drops it. */
  seen: string;
};

const viewOf = (node: HTMLElement) =>
  [node.scrollTop, node.scrollLeft, node.scrollWidth, node.scrollHeight, node.clientWidth, node.clientHeight].join();

const pagesOf = (node: HTMLElement) => Array.from(node.querySelectorAll<HTMLElement>(".sheet-page"));

/** The pages standing side by side: one, or a pair in the two-page spread. */
function rowsOf(pages: HTMLElement[]) {
  const rows: HTMLElement[][] = [];
  for (const page of pages) {
    const row = rows[rows.length - 1];
    if (row && row[0].offsetTop === page.offsetTop) row.push(page);
    else rows.push([page]);
  }
  return rows;
}

/** Shows what is drawn on the sheet a second time. */
const copyOf = (drawn: HTMLCanvasElement) => (canvas: HTMLCanvasElement | null) => {
  if (!canvas) return;
  canvas.width = drawn.width;
  canvas.height = drawn.height;
  canvas.getContext("2d")?.drawImage(drawn, 0, 0);
};

export function HalfPageTurns({ path, scroller, song }: ViewContext) {
  const [on] = useViewOption("halfturns", false);
  const [half, setHalf] = useState<Half | null>(null);
  const pending = useRef<Half | null>(null);
  const show = useCallback((next: Half | null) => {
    pending.current = next;
    setHalf(next);
  }, []);

  useEffect(() => show(null), [on, path, song.pdf, show]);
  useEffect(() => {
    const drop = () => show(null);
    window.addEventListener(JUMP, drop);
    return () => window.removeEventListener(JUMP, drop);
  }, [show]);

  /** True if this turn was ours; otherwise the viewer turns as it always does. */
  const turn = useCallback(
    (direction: 1 | -1) => {
      const node = scroller.current;
      if (!node) return false;
      const rows = rowsOf(pagesOf(node));
      const tops = rows.map(([page]) => page.offsetTop - rows[0][0].offsetTop);
      const waiting = pending.current;
      if (waiting) {
        show(null);
        // Back takes the half turn back; forward completes it.
        if (direction > 0) node.scrollTop = tops[waiting.row];
        return true;
      }
      if (direction < 0 || rows.length < 2) return false;
      const from = node.scrollTop;
      let current = 0;
      while (current + 1 < rows.length && tops[current + 1] <= from + 4) current++;
      const next = rows[current + 1];
      const desk = node.getBoundingClientRect();
      // Nothing to turn to, or all of it is in sight already.
      if (!next || next[0].getBoundingClientRect().bottom <= desk.bottom + 4) return false;
      const pad = parseFloat(getComputedStyle(node).paddingTop) || 0;
      // A page taller than the screen is read down to its foot first, not past it.
      const foot = tops[current] + rows[current][0].offsetHeight + 2 * pad - node.clientHeight;
      if (from < foot - 4) {
        node.scrollTop = Math.min(foot, from + node.clientHeight * 0.85);
        return true;
      }
      const copies = next.flatMap((sheet) => {
        const drawn = sheet.querySelector("canvas");
        const box = sheet.getBoundingClientRect();
        return drawn ? [{ drawn, left: box.left - desk.left, width: box.width, height: box.height }] : [];
      });
      if (copies.length < next.length) return false;
      const page = rows[current][0].getBoundingClientRect();
      show({
        row: current + 1,
        page: rows.slice(0, current + 1).flat().length,
        next: copies,
        top: node.offsetTop,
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
      // A held key is the viewer's: it knows when one must not page through a new song.
      if (event.defaultPrevented || event.repeat || event.altKey || event.ctrlKey || event.metaKey) return;
      const target = event.target as HTMLElement;
      if (document.querySelector(OPEN_OVERLAY)) return;
      if (target.closest?.("input, textarea, select, [contenteditable='true']")) return;
      const { key, shiftKey } = event;
      if (key === "Home" || key === "End") jumped();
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
      if (!from || event.timeStamp - from.time > TAP_MS || (event.target as Element).closest("button:not(.chord-spot)")) return;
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
      // A chord's shape left open hears of this as a press beside it, and closes.
      node.dispatchEvent(new Event("pointerdown", { bubbles: true }));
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
    // What the preview lies over is out of reach: a click there must not open a hidden chord.
    const covered = (event: MouseEvent) => {
      const desk = node.getBoundingClientRect();
      const x = event.clientX - desk.left;
      // A click from the keyboard (detail 0) has no place on the screen.
      if (event.detail && event.clientY - desk.top < half.cut && half.next.some((c) => x >= c.left && x < c.left + c.width))
        event.stopPropagation();
    };
    node.addEventListener("click", covered, true);
    return () => {
      observer.disconnect();
      node.removeEventListener("scroll", check);
      node.removeEventListener("click", covered, true);
    };
  }, [half, scroller, show]);

  if (!on) return null;
  return (
    <>
      <span className="sr-only" role="status">
        {half ? `Top of page ${half.page + 1} above the foot of page ${half.page}` : ""}
      </span>
      {half && (
        <div className="half-turn" style={{ top: half.top }} aria-hidden="true">
          {half.next.map(({ drawn, left, width, height }, column) => (
            <div key={column} className="half-turn-top" style={{ left, width, height: half.cut }}>
              <canvas ref={copyOf(drawn)} style={{ top: half.pad, width, height }} />
            </div>
          ))}
        </div>
      )}
    </>
  );
}
