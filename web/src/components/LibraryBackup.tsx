/** "Back up" and "Restore" for the whole library, with what came of it. */
import { useEffect, useRef, useState } from "react";
import { api, LIBRARY_CHANGED_EVENT } from "../api/client";
import type { RestoreBackupResponse } from "../api/types";
import { useEditor } from "../app/store";
import { errorMessage } from "../app/toasts";
import { shareExports } from "../lib/export";
import { downloadBlob } from "../lib/utils";

/** The server's limit. */
const MAX_ZIP_BYTES = 32 * 1024 * 1024;

const count = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;
const some = (items: string[]) =>
  items.slice(0, 5).join(", ") + (items.length > 5 ? ` and ${items.length - 5} more` : "");

export function restoreSummary({ added, skipped, compilations, favourites, copies, failures }: RestoreBackupResponse) {
  const what = [
    added && count(added, "chart"),
    compilations && count(compilations, "compilation"),
    favourites && count(favourites, "favourite"),
  ].filter(Boolean);
  const restored = [what.slice(0, -1).join(", "), what.at(-1)].filter(Boolean).join(" and ");
  const parts = [
    restored
      ? `Restored ${restored}.`
      : failures.length
        ? "Nothing was restored."
        : "Nothing new: all of it is already here.",
  ];
  if (restored && skipped) parts.push(`${count(skipped, "chart")} already here.`);
  if (copies.length) {
    parts.push(`Added as copies, because a different chart has the name: ${some(copies)}.`);
  }
  if (failures.length) parts.push(`Not restored: ${some(failures)}.`);
  return parts.join(" ");
}

const base64 = (file: File) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
    reader.onerror = () => reject(new Error("the file could not be read"));
    reader.readAsDataURL(file);
  });

export function LibraryBackup() {
  const editor = useEditor();
  const [busy, setBusy] = useState("");
  const [result, setResult] = useState({ text: "", failed: false });
  const input = useRef<HTMLInputElement | null>(null);
  const shown = useRef(true);
  useEffect(() => {
    shown.current = true;
    return () => {
      shown.current = false;
    };
  }, []);

  /** Say it here, or in a toast if the dialog was closed meanwhile. */
  const report = (text: string, failed = false) => {
    if (shown.current) setResult({ text, failed });
    else if (text) editor.toast(text, failed ? "error" : "success");
  };

  const backUp = async () => {
    setBusy("Backing up…");
    report("");
    try {
      await api.settled();
      const { blob, filename } = await api.backup();
      const file = new File([blob], filename, { type: "application/zip" });
      const shared = await shareExports([file]);
      if (shared === "unsupported") downloadBlob(file, filename);
      const unsaved = editor.tabs.some((tab) => tab.path && editor.isDirty(tab));
      // The desktop app asks where to save, and may be cancelled.
      if (shared !== "cancelled" && !window.pywebview) {
        report(`Saved ${filename}.${unsaved ? " Unsaved edits are not in it." : ""}`);
      }
    } catch (error) {
      report(`Backup failed: ${errorMessage(error)}`, true);
    }
    setBusy("");
  };

  const restore = async (file: File) => {
    if (file.size > MAX_ZIP_BYTES) return report("That file is too large to be a chordc backup.", true);
    setBusy("Restoring…");
    report("");
    try {
      await api.settled();
      const done = await api.restoreBackup(await base64(file));
      report(restoreSummary(done), done.failures.length > 0);
    } catch (error) {
      report(`Restore failed: ${errorMessage(error)}`, true);
    }
    // Also after a failure: part of it may have arrived.
    await editor.refreshTree(true);
    window.dispatchEvent(new Event(LIBRARY_CHANGED_EVENT));
    setBusy("");
  };

  return (
    <>
      <div className="storage-actions">
        <button type="button" className="button" disabled={Boolean(busy)} onClick={() => void backUp()}>
          Back up library…
        </button>
        <button type="button" className="button" disabled={Boolean(busy)} onClick={() => input.current?.click()}>
          Restore from backup…
        </button>
        <input
          ref={input}
          type="file"
          accept=".zip,application/zip"
          hidden
          data-testid="restore-input"
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (file) void restore(file);
          }}
        />
      </div>
      <div className="library-backup-status" role="status">
        {(busy || result.text) && (
          <p className={!busy && result.failed ? "form-error" : "muted"}>{busy || result.text}</p>
        )}
      </div>
    </>
  );
}
