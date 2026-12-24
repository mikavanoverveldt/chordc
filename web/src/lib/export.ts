import { api } from "../api/client";
import { isTouch } from "./touch";
import { downloadBlob, fileStem } from "./utils";

export type ExportFormat = "pdf" | "html" | "txt" | "words" | "warnings";

export const EXPORT_FORMATS: Array<{ id: ExportFormat; label: string }> = [
  { id: "pdf", label: "PDF" },
  { id: "html", label: "HTML" },
  { id: "txt", label: "Text" },
  { id: "words", label: "Copy words" },
  { id: "warnings", label: "Warnings JSON" },
];

type ExportOptions = {
  format: ExportFormat;
  source: string;
  name: string;
  compileOptions?: Record<string, unknown>;
  filename?: string;
};

/** The finished export as a File, without saving or sharing it. */
export async function exportToFile(options: ExportOptions): Promise<File> {
  const { blob, filename } = await api.exportFile(
    options.source,
    options.compileOptions ?? {},
    options.format,
    options.filename ?? fileStem(options.name),
  );
  // Share sheets match on the bare type.
  return new File([blob], filename, { type: blob.type.split(";")[0] });
}

/**
 * Phones and tablets: hand the files to the share sheet. "unsupported" means
 * the caller should download instead: a mouse, plain http, a type the browser
 * will not share, or a fetch that outlived the tap that asked for it.
 */
export async function shareExports(files: File[]): Promise<"shared" | "cancelled" | "unsupported"> {
  if (!isTouch() || !navigator.canShare?.({ files })) return "unsupported";
  try {
    await navigator.share({ files });
    return "shared";
  } catch (failure) {
    return (failure as Error).name === "AbortError" ? "cancelled" : "unsupported";
  }
}

/** The last export's share sheet was dismissed, so nothing left the app. */
let dismissed = false;
/** The last export went to the clipboard, not to a file. */
let copied = false;

/**
 * The words of one or more charts, on the clipboard. Where the browser has no
 * clipboard (plain http on a phone) they are downloaded instead.
 */
export async function copyWords(
  charts: Array<() => Promise<Omit<ExportOptions, "format">>>,
): Promise<{ filename: string; size: number; cancelled: boolean }> {
  const files = Promise.all(charts.map(async (chart) => exportToFile({ ...(await chart()), format: "words" })));
  const text = files.then(async (all) => (await Promise.all(all.map((file) => file.text()))).join("\n\n"));
  try {
    // Safari only allows a write that starts inside the tap, so hand it a promise.
    if (typeof ClipboardItem !== "undefined") {
      const blob = text.then((words) => new Blob([words], { type: "text/plain" }));
      await navigator.clipboard.write([new ClipboardItem({ "text/plain": blob })]);
    } else {
      await navigator.clipboard.writeText(await text);
    }
    copied = true;
  } catch {
    // A failed export throws here again; only the clipboard is forgiven.
    for (const file of await files) downloadBlob(file, file.name);
    copied = false;
  }
  const [first] = await files;
  return { filename: first.name, size: (await text).length, cancelled: false };
}

/**
 * One download path for every export entry point.
 *
 * The server compiles the source with the same settings and sanitises the
 * filename, so the editor menu, the home screen and the palette commands all
 * produce the same bytes for the same source.
 */
export async function downloadExport(
  options: ExportOptions,
): Promise<{ filename: string; size: number; cancelled: boolean }> {
  dismissed = false;
  if (options.format === "words") return copyWords([async () => options]);
  const file = await exportToFile(options);
  const shared = await shareExports([file]);
  if (shared === "unsupported") downloadBlob(file, file.name);
  dismissed = shared === "cancelled";
  return { filename: file.name, size: file.size, cancelled: dismissed };
}

/** The desktop app asks where to save, and may be cancelled: claim nothing there. */
export function toastExported(toast: (message: string, kind: "success") => unknown, message: string): void {
  if (copied) toast("Words copied", "success");
  else if (!window.pywebview && !dismissed) toast(message, "success");
  dismissed = false;
  copied = false;
}
