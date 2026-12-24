import type { EditorHandle } from "../editor/types";

export type Theme = string;

export type { EditorHandle };

export type Tab = {
  id: string;
  path: string | null;
  name: string;
  source: string;
  savedSource: string;
  /** Disk revision that `savedSource` came from; sent with every save. */
  revision?: string;
  /** The file changed (or, with a null revision, was deleted) under unsaved work. */
  conflict?: { revision: string | null; dismissed?: boolean };
  recovered?: boolean;
  /** Opened from "Open the sample": not dirty until edited. */
  sample?: boolean;
  /** When the local draft slot for this tab was last written. */
  draftSavedAt?: number;
  /** When the file was last written to disk. */
  savedAt?: number;
  /** Written to Drive since its PDF was last made. */
  pdfStale?: boolean;
  /** Scratch tabs keep their chart overrides in the draft slot. */
  overrides?: Record<string, unknown>;
};

export type ToastKind = "info" | "success" | "warn" | "error";

export type Toast = {
  id: string;
  kind: ToastKind;
  message: string;
  action?: { label: string; run: () => void };
  /** Set while the toast plays its exit animation; removed shortly after. */
  leaving?: boolean;
};

export type CompileStatus = "idle" | "compiling" | "ok" | "stale" | "error";
