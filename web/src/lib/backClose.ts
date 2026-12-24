/**
 * Phones and tablets: the Back button closes the topmost overlay instead of
 * leaving the screen. Each open overlay owns one history entry at the same URL,
 * so the hash routing never sees it.
 */
import { useEffect, useRef } from "react";
import { isTouch } from "./touch";

type Overlay = { close: () => void; href: string };

/** Open overlays by id; a later one sits above an earlier one. */
const open = new Map<number, Overlay>();
let lastId = Date.now();
let traveling = false;
/** A hash waiting to replace the screen's own entry. */
let pendingHash: string | null = null;

const stateId = (): number => window.history.state?.backClose ?? 0;

function goBack() {
  traveling = true;
  window.history.back();
}

function push(id: number, overlay: Overlay) {
  overlay.href = window.location.href;
  window.history.pushState({ backClose: id }, "");
}

function onPopState() {
  traveling = false;
  const at = stateId();
  if (pendingHash !== null) {
    if (at) return goBack();
    const hash = pendingHash;
    pendingHash = null;
    window.location.replace(hash);
    // Overlays that stayed open over the new screen get their entries back.
    setTimeout(() => open.forEach((overlay, id) => push(id, overlay)), 0);
    return;
  }
  for (const [id, overlay] of [...open].reverse()) {
    // Another URL means the app navigated, not that Back was pressed.
    if (id <= at || overlay.href !== window.location.href) continue;
    overlay.close();
    // It refused to close (busy, or must be answered): guard it again.
    setTimeout(() => {
      if (open.get(id) === overlay && stateId() < id) push(id, overlay);
    }, 50);
  }
  // An entry left behind by an overlay that is gone: step over it.
  if (at && !open.has(at)) goBack();
}

/** Register an open overlay; the returned function says it was closed by the app. */
export function openOverlay(close: () => void): () => void {
  window.addEventListener("popstate", onPopState); // added once, however often called
  const id = ++lastId;
  const overlay = { close, href: "" };
  open.set(id, overlay);
  push(id, overlay);
  return () => {
    open.delete(id);
    // Wait a tick: closing often comes with navigating, which must win.
    setTimeout(() => {
      const at = stateId();
      if (!traveling && pendingHash === null && at && !open.has(at)) goBack();
    }, 0);
  };
}

/** Change screens without leaving an entry behind, whatever overlays are on top. */
export function replaceHash(hash: string) {
  if (pendingHash === null && !stateId()) return window.location.replace(hash);
  pendingHash = hash;
  if (!traveling) goBack();
}

export function useBackClose(isOpen: boolean, close: () => void) {
  const latest = useRef(close);
  latest.current = close;
  useEffect(() => {
    if (!isOpen || !isTouch()) return;
    return openOverlay(() => latest.current());
  }, [isOpen]);
}
