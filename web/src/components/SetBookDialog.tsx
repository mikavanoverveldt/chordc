/** A compilation as one PDF, saved or printed, with all its options on one page. */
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

type Feature = "cover" | "contents" | "odd";

const FEATURES: Feature[] = ["cover", "contents", "odd"];
const STORAGE_KEYS: Record<Feature, string> = {
  cover: "chordc.setBook.cover",
  contents: "chordc.setBook.contents",
  odd: "chordc.setBook.odd",
};
const DEFAULTS: Record<Feature, boolean> = { cover: false, contents: true, odd: false };
const TEXTS: Record<Feature, { label: string; detail: string }> = {
  cover: { label: "Cover page", detail: "A simple clean title page with the set name" },
  contents: { label: "Contents page", detail: "Number, title, key and page of each song" },
  odd: {
    label: "Start each song on an odd page",
    detail: "Adds a blank page when needed so every song starts on a right-hand page",
  },
};

const ORDERS: Record<SortState["field"], [asc: string, desc: string]> = {
  set: ["set order", "set order"],
  played: ["played longest ago first", "last played first"],
  title: ["by title", "by title, Z to A"],
  key: ["by key", "by key, last first"],
  pages: ["shortest first", "longest first"],
  edited: ["oldest edit first", "last edited first"],
};

const storedFeature = (feature: Feature) => {
  try {
    const value = window.localStorage.getItem(STORAGE_KEYS[feature]);
    return value === null ? DEFAULTS[feature] : value !== "0";
  } catch {
    return DEFAULTS[feature]; // private mode: remembered for this time only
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
  const [features, setFeatures] = useState<Record<Feature, boolean>>(() => ({
    cover: storedFeature("cover"),
    contents: storedFeature("contents"),
    odd: storedFeature("odd"),
  }));
  const [busy, setBusy] = useState(false);
  /** Closing the dialog calls the export off. */
  const open = useRef(true);
  useEffect(() => {
    open.current = true;
    return () => {
      open.current = false;
    };
  }, []);

  const choose = (feature: Feature, next: boolean) => {
    setFeatures((previous) => ({ ...previous, [feature]: next }));
    try {
      window.localStorage.setItem(STORAGE_KEYS[feature], next ? "1" : "0");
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
      const { blob } = await api.exportSet(
        charts,
        preferences.chartDefaults,
        features.contents,
        name,
        headings,
        features.cover,
        features.odd,
      );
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
      {FEATURES.map((feature) => (
        <div className="set-book-option" key={feature}>
          <span>
            {TEXTS[feature].label}
            <small>{TEXTS[feature].detail}</small>
          </span>
          <Switch
            label={TEXTS[feature].label}
            checked={features[feature]}
            onChange={(next) => choose(feature, next)}
          />
        </div>
      ))}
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
