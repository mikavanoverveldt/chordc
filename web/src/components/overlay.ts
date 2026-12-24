import type { KeyboardEvent } from "react";

/** Longer than --dur-exit, so the fade has finished when the copy goes. */
const EXIT_MS = 160;

/**
 * Exit animations for overlays, as a `ref` callback. React removes the real
 * element at once (listeners, focus trap and all); an inert, anonymous copy
 * stays just long enough to fade out, styled by `[data-closing]`.
 */
export function exitGhost(node: HTMLElement | null) {
  if (!node) return;
  const parent = node.parentNode;
  return () =>
    queueMicrotask(() => {
      // Still connected: StrictMode only detached the ref, nothing closed.
      if (node.isConnected || !parent?.isConnected) return;
      const ghost = node.cloneNode(true) as HTMLElement;
      for (const element of [ghost, ...ghost.querySelectorAll("*")]) {
        for (const name of ["id", "role", "data-testid", "data-feature", "data-command"]) {
          element.removeAttribute(name);
        }
      }
      ghost.setAttribute("data-closing", "");
      ghost.setAttribute("aria-hidden", "true");
      ghost.setAttribute("inert", "");
      parent.appendChild(ghost);
      window.setTimeout(() => ghost.remove(), EXIT_MS);
    });
}

/** For motion scripted in JS; CSS motion is switched off in base.css. */
export const reducedMotion = () =>
  document.documentElement.dataset.reduceMotion === "true" ||
  Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);

/** Arrows, Home, End and first-letter jumps among the items of the focused menu. */
export function menuKeys(event: KeyboardEvent<HTMLElement>) {
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  const menu = (event.target as HTMLElement).closest('[role="menu"]');
  if (!menu) return;
  const items = Array.from(
    menu.querySelectorAll<HTMLButtonElement>('[role^="menuitem"]:not(:disabled)'),
  ).filter((item) => item.closest('[role="menu"]') === menu);
  const at = items.indexOf(document.activeElement as HTMLButtonElement);
  let next: HTMLButtonElement | undefined;
  if (event.key === "ArrowDown") next = items[(at + 1) % items.length];
  else if (event.key === "ArrowUp") next = items.at(at <= 0 ? -1 : at - 1);
  else if (event.key === "Home") next = items[0];
  else if (event.key === "End") next = items.at(-1);
  else if (event.key.length === 1 && event.key !== " ") {
    const letter = event.key.toLowerCase();
    next = [...items.slice(at + 1), ...items].find((item) =>
      item.textContent?.trim().toLowerCase().startsWith(letter),
    );
  } else return;
  event.preventDefault();
  event.stopPropagation();
  next?.focus();
}
