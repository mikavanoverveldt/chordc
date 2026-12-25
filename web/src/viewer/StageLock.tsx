/**
 * Full screen for the stage: only the sheet, so nothing is hit by accident. Page turns
 * go on into the neighbouring songs as they always do (pedalNextSong.ts).
 */
import { useEffect, useRef, useState } from "react";
import { LockIcon } from "../components/icons";
import { useBackClose } from "../lib/backClose";
import { isTouch, useTouch } from "../lib/touch";
import { useWakeLock } from "./touchReading";
import type { ViewContext } from "./viewOptions";

export const STAGE_LOCK = "chordc:stage-lock";
const HOLD_MS = 1000;
const HINT_MS = 3000;

export const enterStageLock = () => void window.dispatchEvent(new Event(STAGE_LOCK));

/** The browser's full screen, or the desktop window's. Where there is neither, the lock still works. */
function fullScreen(on: boolean) {
  const desktop = window.pywebview?.api;
  if (desktop?.set_fullscreen) void desktop.set_fullscreen(on);
  else if (on) void document.documentElement.requestFullscreen?.()?.catch(() => {});
  else if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
}

export function StageLock({ scroller }: ViewContext) {
  const [locked, setLocked] = useState(false);
  const [holding, setHolding] = useState(false);
  const [hint, setHint] = useState(false);
  const timer = useRef<number>(undefined);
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
    window.addEventListener(STAGE_LOCK, enter);
    return () => window.removeEventListener(STAGE_LOCK, enter);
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
    scroller.current?.focus({ preventScroll: true });

    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      if (document.querySelector('[role="menu"], [role="dialog"], dialog[open]')) return;
      event.preventDefault();
      setLocked(false);
    };
    // With a mouse, losing full screen is Esc (the browser keeps that key to itself).
    // By finger it is a stray swipe, and the lock stays.
    const onFullScreen = () => {
      if (!document.fullscreenElement && !isTouch()) setLocked(false);
    };
    window.addEventListener("keydown", onKey);
    document.addEventListener("fullscreenchange", onFullScreen);
    return () => {
      window.removeEventListener("keydown", onKey);
      document.removeEventListener("fullscreenchange", onFullScreen);
      window.clearTimeout(timer.current);
      setHolding(false);
      delete document.documentElement.dataset.stageLock;
      fullScreen(false);
    };
  }, [locked, scroller]);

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
