/**
 * Full screen for the stage: only the sheet, so nothing is hit by accident. A page
 * turn past either end (arrows, Page keys, Space, a foot pedal) changes song.
 */
import { useEffect, useRef, useState } from "react";
import { LockIcon } from "../components/icons";
import { useBackClose } from "../lib/backClose";
import { isTouch, useTouch } from "../lib/touch";
import { useWakeLock } from "./touchReading";
import type { ViewContext } from "./viewOptions";

const ENTER = "chordc:stage-lock";
const HOLD_MS = 1000;
const HINT_MS = 3000;

export const enterStageLock = () => void window.dispatchEvent(new Event(ENTER));

/** The browser's full screen, or the desktop window's. Where there is neither, the lock still works. */
function fullScreen(on: boolean) {
  const desktop = window.pywebview?.api;
  if (desktop?.set_fullscreen) void desktop.set_fullscreen(on);
  else if (on) void document.documentElement.requestFullscreen?.()?.catch(() => {});
  else if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
}

/** 1 turns forward, -1 back, 0 is not a page turn: the viewer's own keys. */
function turnOf({ key, shiftKey }: KeyboardEvent) {
  if (["PageDown", "ArrowRight", "ArrowDown"].includes(key) || (key === " " && !shiftKey)) return 1;
  return ["PageUp", "ArrowLeft", "ArrowUp", " "].includes(key) ? -1 : 0;
}

export function StageLock(view: ViewContext) {
  const [locked, setLocked] = useState(false);
  const [holding, setHolding] = useState(false);
  const [hint, setHint] = useState(false);
  const timer = useRef<number>(undefined);
  const latest = useRef(view);
  latest.current = view;
  const touch = useTouch();
  const leave = () => setLocked(false);
  useBackClose(locked, leave);
  useWakeLock(locked);

  useEffect(() => {
    const enter = () => {
      fullScreen(true);
      setLocked(true);
      setHint(true);
    };
    window.addEventListener(ENTER, enter);
    return () => window.removeEventListener(ENTER, enter);
  }, []);

  useEffect(() => {
    if (!hint) return;
    const timeout = window.setTimeout(() => setHint(false), HINT_MS);
    return () => window.clearTimeout(timeout);
  }, [hint]);

  useEffect(() => {
    if (!locked) return;
    document.documentElement.dataset.stageLock = "";
    // The button that had the keyboard is gone; the sheet takes it.
    latest.current.scroller.current?.focus({ preventScroll: true });

    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
      if (document.querySelector('[role="menu"], [role="dialog"], dialog[open]')) return;
      if (event.key === "Escape") {
        event.preventDefault();
        return setLocked(false);
      }
      const step = turnOf(event);
      const { scroller, set, path, song, onSelect } = latest.current;
      const node = scroller.current;
      const typing = event.key === " " ? "input, textarea, select, button" : "input, textarea, select";
      if (!step || !node || (event.target as HTMLElement).closest?.(typing)) return;
      const atEnd =
        step > 0 ? node.scrollTop + node.clientHeight >= node.scrollHeight - 2 : node.scrollTop <= 1;
      if (!atEnd) return;
      event.preventDefault();
      // A held key stops at the end of the song, and a sheet still loading is not skipped.
      if (event.repeat || !(song.current || song.status === "error")) return;
      if (song.current && node.dataset.openAtEnd === path) return;
      const other = set.charts[set.charts.findIndex((chart) => chart.path === path) + step];
      if (!other) return;
      // Turning back is turning a page: the song before opens at its end.
      if (step < 0) node.dataset.openAtEnd = other.path;
      else delete node.dataset.openAtEnd;
      onSelect(other.path);
    };
    // With a mouse, losing full screen is Esc (the browser keeps that key to itself).
    // By finger it is a stray swipe, and the lock stays.
    const onFullScreen = () => {
      if (!document.fullscreenElement && !isTouch()) setLocked(false);
    };
    // Ahead of the viewer's own keys, to see where the sheet is before it turns.
    window.addEventListener("keydown", onKey, true);
    document.addEventListener("fullscreenchange", onFullScreen);
    return () => {
      window.removeEventListener("keydown", onKey, true);
      document.removeEventListener("fullscreenchange", onFullScreen);
      window.clearTimeout(timer.current);
      setHolding(false);
      delete document.documentElement.dataset.stageLock;
      fullScreen(false);
    };
  }, [locked]);

  if (!locked) return null;

  const press = () => {
    window.clearTimeout(timer.current);
    setHolding(true);
    timer.current = window.setTimeout(leave, HOLD_MS);
  };
  /** Let go too soon: say what it takes. */
  const release = () => {
    if (!holding) return;
    window.clearTimeout(timer.current);
    setHolding(false);
    setHint(true);
  };

  return (
    <div className="stage-lock">
      <button
        type="button"
        className={holding ? "is-holding" : ""}
        aria-label="Leave full screen (hold for one second)"
        onPointerDown={(event) => event.button === 0 && press()}
        onPointerUp={release}
        onPointerLeave={release}
        onPointerCancel={release}
        onContextMenu={(event) => event.preventDefault()}
        onKeyDown={(event) => {
          if (event.key !== "Enter" && event.key !== " ") return;
          event.preventDefault();
          if (!event.repeat) press();
        }}
        onKeyUp={release}
        onBlur={release}
        // A click with neither pointer nor key comes from a screen reader, which cannot hold.
        onClick={(event) => event.detail === 0 && leave()}
      >
        <LockIcon />
        <svg className="stage-lock-ring" viewBox="0 0 44 44" aria-hidden="true">
          <circle cx="22" cy="22" r="20" pathLength="100" />
        </svg>
      </button>
      <span className="stage-lock-hint" role="status">
        {hint && (touch ? "Hold the lock to leave" : "Hold the lock or press Esc to leave")}
      </span>
    </div>
  );
}
