export const LIBRARY_DRAG_TYPE = "application/x-chordc-charts";

export function hasLibraryDrag(dataTransfer: DataTransfer): boolean {
  return Array.from(dataTransfer.types).includes(LIBRARY_DRAG_TYPE);
}

export function readLibraryDrag(dataTransfer: DataTransfer): string[] {
  try {
    const parsed: unknown = JSON.parse(dataTransfer.getData(LIBRARY_DRAG_TYPE));
    return Array.isArray(parsed)
      ? parsed.filter((item): item is string => typeof item === "string")
      : [];
  } catch {
    return [];
  }
}

export function writeLibraryDrag(dataTransfer: DataTransfer, paths: string[]): void {
  dataTransfer.setData(LIBRARY_DRAG_TYPE, JSON.stringify(paths));
  // Folders move charts; compilations only add a reference ("copy").
  dataTransfer.effectAllowed = "copyMove";
}

export function setLibraryDragImage(
  dataTransfer: DataTransfer,
  title: string,
  count: number,
): void {
  const ghost = document.createElement("div");
  ghost.className = "home-drag-ghost";
  const label = document.createElement("strong");
  label.textContent = title;
  ghost.appendChild(label);
  if (count > 1) {
    const badge = document.createElement("span");
    badge.className = "home-drag-count";
    badge.textContent = String(count);
    ghost.appendChild(badge);
  }
  document.body.appendChild(ghost);
  dataTransfer.setDragImage(ghost, 12, 12);
  window.setTimeout(() => ghost.remove(), 0);
}
