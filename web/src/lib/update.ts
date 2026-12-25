/** A newer version of the browser-only site, waiting; see browser/offline.ts. */
type Apply = () => Promise<boolean>; // false if the page stays
let apply: Apply | null = null;
const listeners = new Set<() => void>();

export const pendingUpdate = () => apply;

export function setPendingUpdate(next: Apply | null): void {
  apply = next;
  listeners.forEach((listener) => listener());
}

export function watchUpdate(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}
