import { exportToFile } from "./export";

type Chart = { source: string; name: string; compileOptions?: Record<string, unknown> };
type Toast = (message: string, kind: "success" | "error") => unknown;

/** Chat apps keep the columns aligned only inside a ``` block. */
async function chatText(charts: Array<() => Promise<Chart>>): Promise<string> {
  const texts: string[] = [];
  for (const chart of charts) {
    const file = await exportToFile({ format: "chat", ...(await chart()) });
    texts.push(await file.text());
  }
  return "```\n" + texts.join("\n\n") + "```\n";
}

async function writeClipboard(text: Promise<string>): Promise<void> {
  // Safari only allows a write that starts inside the tap, so hand it the promise.
  if (navigator.clipboard?.write && typeof ClipboardItem !== "undefined") {
    const blob = text.then((value) => new Blob([value], { type: "text/plain" }));
    blob.catch(() => undefined); // reported by the await below
    try {
      await navigator.clipboard.write([new ClipboardItem({ "text/plain": blob })]);
      return;
    } catch {
      // Fall through: an older browser, or the text itself failed.
    }
  }
  const value = await text;
  try {
    await navigator.clipboard.writeText(value);
    return;
  } catch {
    // Plain http (a phone on the local network) has no clipboard API.
  }
  const focused = document.activeElement as HTMLElement | null;
  const area = document.createElement("textarea");
  area.value = value;
  area.readOnly = true; // no on-screen keyboard
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.append(area);
  area.select();
  const copied = document.execCommand?.("copy");
  area.remove();
  focused?.focus();
  if (!copied) throw new Error("the browser did not allow it");
}

/** The charts as plain text on the clipboard, with a toast either way. */
export async function copyAsText(charts: Array<() => Promise<Chart>>, toast: Toast): Promise<void> {
  try {
    await writeClipboard(chatText(charts));
    toast(
      charts.length === 1 ? "Copied as text" : `Copied ${charts.length} charts as text`,
      "success",
    );
  } catch (failure) {
    toast("Could not copy: " + (failure as Error).message, "error");
  }
}
