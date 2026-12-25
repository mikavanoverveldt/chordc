/** A compilation as one PDF, saved or printed: every song, with or without a contents page. */
import { useEffect, useRef, useState } from "react";
import * as pdfjs from "pdfjs-dist";
import { api } from "../api/client";
import type { LibraryChart, SetBreak } from "../api/types";
import { mergeCompileOptions } from "../app/compile";
import { useEditor } from "../app/store";
import { errorMessage } from "../app/toasts";
import { shareExports, toastExported } from "../lib/export";
import type { SortState } from "../lib/libraryOps";
import { downloadBlob, titleStem } from "../lib/utils";
import { printSheet } from "../viewer/printSheet";
import { Modal } from "./Modal";
import { Switch } from "./SettingsWindow";

const CONTENTS_KEY = "chordc.setBook.contents";

const ORDERS: Record<SortState["field"], [asc: string, desc: string]> = {
  set: ["set order", "set order"],
  played: ["played longest ago first", "last played first"],
  title: ["by title", "by title, Z to A"],
  key: ["by key", "by key, last first"],
  pages: ["shortest first", "longest first"],
  edited: ["oldest edit first", "last edited first"],
};

const storedContents = () => {
  try {
    return window.localStorage.getItem(CONTENTS_KEY) !== "0";
  } catch {
    return true;
  }
};

export function SetBookDialog({
  name,
  songs,
  breaks = [],
  sort,
  print,
  onClose,
}: {
  name: string;
  /** In playing order. */
  songs: LibraryChart[];
  /** Headings for the contents page; they belong to the set order only. */
  breaks?: SetBreak[];
  sort: SortState;
  print: boolean;
  onClose: () => void;
}) {
  const { tabs, preferences, toast } = useEditor();
  const [contents, setContents] = useState(storedContents);
  const [busy, setBusy] = useState(false);
  /** Closing the dialog calls the export off. */
  const open = useRef(true);
  useEffect(() => {
    open.current = true;
    return () => {
      open.current = false;
    };
  }, []);

  const choose = (next: boolean) => {
    setContents(next);
    try {
      window.localStorage.setItem(CONTENTS_KEY, next ? "1" : "0");
    } catch {
      /* private mode: remembered for this time only */
    }
  };

  const run = async () => {
    setBusy(true);
    try {
      const charts = [];
      for (const song of songs) {
        // As the viewer shows it: unsaved text wins, and so do the chart's own options.
        const source =
          tabs.find((tab) => tab.path === song.path)?.source ??
          (await api.readFile(song.path)).source ??
          "";
        if (!open.current) return;
        const options = mergeCompileOptions(
          source,
          preferences.chartDefaults,
          preferences.chartOverrides[song.path],
        );
        charts.push({ name: song.title, source, options });
      }
      const headings = (sort.field === "set" ? breaks : []).map(({ name, before }) => {
        const at = songs.findIndex((song) => song.path === before);
        return { at: at < 0 ? songs.length : at, name };
      });
      const { blob } = await api.exportSet(charts, preferences.chartDefaults, contents, name, headings);
      if (!open.current) return;
      if (print) {
        const task = pdfjs.getDocument({ data: new Uint8Array(await blob.arrayBuffer()) });
        try {
          await printSheet(await task.promise, () => open.current);
        } finally {
          void task.destroy();
        }
      } else {
        const file = new File([blob], `${titleStem(name) || "set"}.pdf`, { type: "application/pdf" });
        const shared = await shareExports([file]);
        if (shared === "unsupported") downloadBlob(file, file.name);
        if (shared !== "cancelled") toastExported(toast, `Exported ${file.name}`);
      }
      onClose();
    } catch (failure) {
      if (!open.current) return;
      toast(`Could not ${print ? "print" : "export"} ${name}: ${errorMessage(failure)}`, "error");
      setBusy(false);
    }
  };

  return (
    <Modal
      title={print ? "Print set" : "Export as one PDF"}
      onClose={onClose}
      testId="set-book-dialog"
      initialFocus='[data-autofocus="run"]'
    >
      <p>
        <strong>{name}</strong>: {songs.length} song{songs.length === 1 ? "" : "s"}, each on a new
        page, in the order the list shows ({ORDERS[sort.field][sort.direction === "asc" ? 0 : 1]}).
      </p>
      <div className="set-book-option">
        <span>
          Contents page
          <small>Number, title, key and page of each song</small>
        </span>
        <Switch label="Contents page" checked={contents} onChange={choose} />
      </div>
      <div className="modal-actions">
        <button type="button" className="button" onClick={onClose}>
          Cancel
        </button>
        <button
          type="button"
          className="button primary"
          data-autofocus="run"
          aria-busy={busy}
          disabled={busy}
          onClick={() => void run()}
        >
          {busy ? "Preparing…" : print ? "Print" : "Export PDF"}
        </button>
      </div>
    </Modal>
  );
}
