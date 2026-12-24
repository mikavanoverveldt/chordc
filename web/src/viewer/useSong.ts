/** One song as the viewer shows it: its text, the editor's options plus a key shift, the PDF. */
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { CompileResult, OptionValues } from "../api/types";
import { mergeCompileOptions } from "../app/compile";
import { useEditor } from "../app/store";
import { errorMessage } from "../app/toasts";
import { usePrefetch, useSheetCache } from "./prefetch";

/** Keeps a shift within -11..11; a full octave is back where it started. */
export const wrapShift = (semitones: number) => semitones % 12 || 0;

/** The editor's options for a chart, plus the viewer's key shift. */
function viewOptions(
  source: string,
  defaults: OptionValues,
  overrides: OptionValues | undefined,
  shift: number,
) {
  const options = mergeCompileOptions(source, defaults, overrides);
  if (shift) options.transpose = Number(options.transpose || 0) + shift;
  return options;
}

type File = { path: string; source?: string; error?: string };
type Page = {
  path: string;
  compile: CompileResult | null;
  pdf: ArrayBuffer | null;
  error: string | null;
  /** What `pdf` was made from. */
  source?: string;
  options?: string;
};

/** `around` are the songs to have ready, each with its own shift from `shifts`. */
export function useSong(
  path: string | null,
  shift: number,
  around: string[] = [],
  shifts: Record<string, number> = {},
) {
  const { tabs, preferences } = useEditor();
  const load = useSheetCache();
  // An open tab wins, so unsaved edits show. The disk poll keeps clean tabs fresh.
  const tabSource = tabs.find((tab) => tab.path === path)?.source;
  const hasTab = tabSource !== undefined;
  const [file, setFile] = useState<File | null>(null);
  const [page, setPage] = useState<Page | null>(null);

  useEffect(() => {
    if (path === null || hasTab) return;
    let alive = true;
    let revision: string | undefined;
    setFile(null);
    api.readFile(path).then(
      (answer) => {
        if (!alive) return;
        revision = answer.revision;
        setFile({ path, source: answer.source });
      },
      (error) => alive && setFile({ path, error: errorMessage(error) }),
    );
    // Changes made outside the app. A file that is gone or unreadable keeps its page.
    const recheck = () =>
      void api.pollFile(path, revision).then(
        (answer) => {
          if (!alive || answer.unchanged || answer.source === undefined) return;
          revision = answer.revision;
          setFile({ path, source: answer.source });
        },
        () => {},
      );
    window.addEventListener("focus", recheck);
    return () => {
      alive = false;
      window.removeEventListener("focus", recheck);
    };
  }, [path, hasTab]);

  const read = file && file.path === path ? file : null;
  const source = tabSource ?? read?.source;
  const overrides = path === null ? undefined : preferences.chartOverrides[path];

  const compileOptions = useMemo(
    () => viewOptions(source ?? "", preferences.chartDefaults, overrides, shift),
    [source, preferences.chartDefaults, overrides, shift],
  );
  const optionsKey = JSON.stringify(compileOptions);

  useEffect(() => {
    if (path === null || source === undefined) return;
    const controller = new AbortController();
    let alive = true;
    // A failure keeps the last good page of this song, never another song's.
    const fail = (error: string) =>
      setPage((old) =>
        old?.path === path ? { ...old, error } : { path, compile: null, pdf: null, error },
      );
    load(source, optionsKey, controller.signal).then(
      (compile) => {
        if (!alive) return;
        if (!compile.ok || !compile.pdf_base64) {
          fail(compile.error || "This song could not be turned into a sheet");
          return;
        }
        const pdf = Uint8Array.from(atob(compile.pdf_base64), (char) => char.charCodeAt(0)).buffer;
        setPage({ path, compile, pdf, error: null, source, options: optionsKey });
      },
      (error) => alive && fail(errorMessage(error)),
    );
    return () => {
      alive = false;
      controller.abort();
    };
  }, [path, source, optionsKey, load]);

  const shown = page && page.path === path ? page : null;
  const error = (hasTab ? null : read?.error) ?? shown?.error ?? null;
  const status: "loading" | "ready" | "error" = error ? "error" : shown ? "ready" : "loading";

  // The page on screen may still be the one for the previous text or options.
  const current =
    status === "ready" && shown?.source === source && shown?.options === optionsKey;

  const prefetch = useCallback(
    async (other: string) => {
      const text =
        tabs.find((tab) => tab.path === other)?.source ?? (await api.readFile(other)).source;
      const { chartDefaults, chartOverrides } = preferences;
      const options = viewOptions(text, chartDefaults, chartOverrides[other], shifts[other] ?? 0);
      await load(text, JSON.stringify(options));
    },
    [tabs, preferences, shifts, load],
  );
  usePrefetch(current || status === "error", around, prefetch);

  return {
    status,
    current,
    source: source ?? "",
    compileOptions,
    pdf: shown?.pdf ?? null,
    compile: shown?.compile ?? null,
    error,
    key: shown?.compile?.metadata.sheet_key ?? "",
  };
}
