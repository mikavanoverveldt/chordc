export function debounce<Args extends unknown[]>(
  wait: number,
  run: (...args: Args) => void,
): ((...args: Args) => void) & { cancel: () => void; flush: () => void } {
  let timer: ReturnType<typeof setTimeout> | null = null;
  let saved: Args | null = null;
  const invoke = () => {
    const args = saved || ([] as unknown as Args);
    saved = null;
    timer = null;
    run(...args);
  };
  const debounced = (...args: Args) => {
    saved = args;
    if (timer !== null) clearTimeout(timer);
    timer = setTimeout(invoke, wait);
  };
  debounced.cancel = () => {
    if (timer !== null) clearTimeout(timer);
    timer = null;
    saved = null;
  };
  debounced.flush = () => {
    if (timer === null) return;
    clearTimeout(timer);
    invoke();
  };
  return debounced;
}

export function formatMs(value: number): string {
  if (!Number.isFinite(value)) return "—";
  return value < 10 ? `${value.toFixed(1)} ms` : `${Math.round(value)} ms`;
}

export function timeAgo(timestamp: number): string {
  const seconds = Math.max(0, Math.round((Date.now() - timestamp) / 1000));
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return new Date(timestamp).toLocaleString();
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function downloadText(text: string, filename: string, type = "text/plain"): void {
  downloadBlob(new Blob([text], { type: `${type};charset=utf-8` }), filename);
}

export function lineStart(source: string, line: number): number {
  const lines = source.split("\n");
  let offset = 0;
  for (let i = 0; i < line - 1 && i < lines.length; i += 1) offset += lines[i].length + 1;
  return offset;
}

export function fileStem(name: string): string {
  return (name.split("/").pop() || "chart").replace(/\.[^.]+$/, "");
}

/** For searching: no case, no accents. */
export function foldText(text: string): string {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

/** A chart title as a file name stem that Windows accepts; "" if nothing is left. */
export function titleStem(title: string): string {
  return [...title.replace(/[\\/:*?"<>|\p{Cc}]/gu, "-")]
    .slice(0, 80)
    .join("")
    .replace(/^[.\s]+|[.\s]+$/g, "") // a leading dot hides the file
    .replace(/^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?=\s*(\.|$))/i, "$1_");
}

/** `base.ext`, numbered if needed; names differing only in case count as taken. */
export function uniqueName(existing: string[], base: string, ext = ".txt"): string {
  const taken = new Set(existing.map((name) => name.toLowerCase()));
  let name = base + ext;
  for (let n = 2; taken.has(name.toLowerCase()); n += 1) name = `${base}-${n}${ext}`;
  return name;
}

export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function titleCase(text: string): string {
  return text.replace(/(^|\s)\S/g, (ch) => ch.toUpperCase());
}
