/** Hands-free autoscroll: the sheet moves at the song's pace while both hands play. */
import { useEffect, useRef, useState } from "react";
import { CloseIcon, MinusIcon, PauseIcon, PlayIcon, PlusIcon } from "../components/icons";
import { parseFrontMatter } from "../lib/frontmatter";
import { useWakeLock } from "./touchReading";
import { useViewOption, type ViewContext } from "./viewOptions";

export const AUTOSCROLL_EVENT = "chordc:autoscroll";
const DEFAULT_SECONDS = 210;
/** How far down the screen the line being played is held. */
const READING_LINE = 0.35;

/** Seconds for a front-matter `duration: 3:45`, else null. */
export function parseDuration(text = "") {
  const match = /^(\d+):([0-5]\d)$/.exec(text.trim());
  return match ? Number(match[1]) * 60 + Number(match[2]) || null : null;
}

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

export function Autoscroll({ path, song, scroller, toast }: ViewContext) {
  const [mode, setMode] = useState<"off" | "running" | "paused">("off");
  // Steps of 10% faster (or slower, below zero) than the song's duration says.
  const [steps, setSteps] = useViewOption(`autoscroll:${path}`, 0);
  const duration = parseDuration(parseFrontMatter(song.source).fields.duration) ?? DEFAULT_SECONDS;
  const seconds = Math.max(1, Math.round(duration / 1.1 ** steps));
  const [wait, setWait] = useState(0);
  /** `at`: the line being played, in sheet pixels. `written`: the scroll position we left behind. */
  const place = useRef({ at: 0, written: -1 });
  const faster = (by: number) => setSteps(Math.min(12, Math.max(-12, steps + by)));
  useWakeLock(mode === "running");

  useEffect(() => setMode("off"), [path]);

  const toggle = () => {
    const node = scroller.current;
    if (mode === "off" || !node) return;
    // Play again at the end of the song starts it over.
    if (mode === "paused" && node.scrollTop >= node.scrollHeight - node.clientHeight - 1) node.scrollTop = 0;
    setMode(mode === "running" ? "paused" : "running");
  };

  const startStop = () => {
    const node = scroller.current;
    if (mode !== "off") return setMode("off");
    if (!node) return;
    const max = node.scrollHeight - node.clientHeight;
    // The desk's own padding is not worth scrolling.
    if (max <= 24) return toast("The whole song is already on screen");
    if (node.scrollTop >= max - 1) node.scrollTop = 0;
    place.current.written = -1;
    setWait(0);
    setMode("running");
  };

  const onKey = (event: KeyboardEvent) => {
    if (mode === "off" || event.defaultPrevented || event.metaKey) return;
    // AltGr, which some layouts need for [ and ], reports Ctrl and Alt together.
    if (event.ctrlKey !== event.altKey) return;
    const target = event.target as HTMLElement;
    if (target.closest?.("input, textarea, select, [contenteditable='true']")) return;
    if (document.querySelector('[role="menu"], [role="dialog"], dialog[open]')) return;
    if (event.key === " " && !event.shiftKey && !target.closest?.("button")) {
      if (!event.repeat) toggle();
    } else if (event.key === "[") faster(-1);
    else if (event.key === "]") faster(1);
    else return;
    event.preventDefault();
  };

  const handlers = useRef({ startStop, onKey, toggle });
  handlers.current = { startStop, onKey, toggle };
  useEffect(() => {
    const run = () => handlers.current.startStop();
    const key = (event: KeyboardEvent) => handlers.current.onKey(event);
    window.addEventListener(AUTOSCROLL_EVENT, run);
    // Capture: Space must reach us before the viewer turns the page with it.
    window.addEventListener("keydown", key, true);
    return () => {
      window.removeEventListener(AUTOSCROLL_EVENT, run);
      window.removeEventListener("keydown", key, true);
    };
  }, []);

  // A tap or click on the sheet pauses and resumes; a finger that swipes or scrolls sends no click.
  const active = mode !== "off";
  useEffect(() => {
    const node = scroller.current;
    if (!node || !active) return;
    const tap = () => handlers.current.toggle();
    node.addEventListener("click", tap);
    return () => node.removeEventListener("click", tap);
  }, [active, scroller]);

  useEffect(() => {
    const node = scroller.current;
    if (!node || mode !== "running") return;
    let frame = 0;
    let last: number | undefined;
    let quiet = 0;
    let held = false;
    // While a finger or the mouse is on the sheet, the position is theirs.
    const hold = () => (held = true);
    const release = () => (held = false);
    node.addEventListener("touchstart", hold, { passive: true });
    node.addEventListener("mousedown", hold);
    const releases = ["touchend", "touchcancel", "mouseup"];
    releases.forEach((type) => window.addEventListener(type, release));
    const step = (now: number) => {
      // A hidden tab stops the frames; do not jump ahead on return.
      const elapsed = last === undefined ? 0 : Math.min(0.1, (now - last) / 1000);
      last = now;
      frame = requestAnimationFrame(step);
      const spot = place.current;
      const lead = node.clientHeight * READING_LINE;
      const top = node.scrollTop;
      if (Math.abs(top - spot.written) > 0.5) {
        // Someone else scrolled (or we are starting): carry on from there.
        if (spot.written >= 0) quiet = now + 300;
        spot.written = top;
        spot.at = top > 0 ? top + lead : 0;
        return;
      }
      if (held || now < quiet) return;
      const speed = node.scrollHeight / seconds;
      spot.at += speed * elapsed;
      // At the top, nothing moves until the song has reached the reading line.
      setWait(Math.max(0, Math.ceil((lead - spot.at) / speed)));
      const max = node.scrollHeight - node.clientHeight;
      if (spot.at <= lead) return;
      node.scrollTop = Math.min(max, spot.at - lead);
      spot.written = node.scrollTop;
      if (spot.at - lead >= max) setMode("paused");
    };
    frame = requestAnimationFrame(step);
    return () => {
      cancelAnimationFrame(frame);
      node.removeEventListener("touchstart", hold);
      node.removeEventListener("mousedown", hold);
      releases.forEach((type) => window.removeEventListener(type, release));
    };
  }, [mode, seconds, scroller]);

  if (mode === "off") return null;
  const running = mode === "running";
  return (
    <div className="viewer-autoscroll" role="group" aria-label="Autoscroll">
      <button type="button" className="icon-button" aria-label={running ? "Pause" : "Resume"} title={`${running ? "Pause" : "Resume"} (Space)`} onClick={toggle}>
        {running ? <PauseIcon /> : <PlayIcon />}
      </button>
      <button type="button" className="icon-button" aria-label="Slower" title="Slower ([)" onClick={() => faster(-1)}>
        <MinusIcon />
      </button>
      <span className="viewer-autoscroll-time" aria-live="polite" title="Time for the whole song">
        {clock(seconds)}
      </span>
      <button type="button" className="icon-button" aria-label="Faster" title="Faster (])" onClick={() => faster(1)}>
        <PlusIcon />
      </button>
      {running && wait > 0 && <span className="viewer-autoscroll-wait">Starts in {clock(wait)}</span>}
      <button type="button" className="icon-button" aria-label="Stop autoscroll" title="Stop (A)" onClick={() => setMode("off")}>
        <CloseIcon />
      </button>
    </div>
  );
}
