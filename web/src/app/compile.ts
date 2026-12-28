/** Chart options, compile preview, effective options and highlight tokens. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import type {
  CompileResult,
  EffectiveOptionsResponse,
  OptionValues,
  TokenLine,
} from "../api/types";
import { LAYOUT_KEYS } from "../lib/chartLayout";
import { parseFrontMatter } from "../lib/frontmatter";
import { debounce } from "../lib/utils";
import type { Preferences } from "../preferences/schema";
import type { PreferencesState } from "./preferences";
import type { TabsState } from "./tabs";
import type { ShowToast } from "./toasts";
import type { CompileStatus, Tab } from "./types";

/** Options whose value is owned by a front-matter field when present. */
const FRONT_MATTER_OPTIONS = ["title", "artist", "kicker", "key", "url", "date", "lyrics", ...LAYOUT_KEYS];

const NO_OVERRIDES: OptionValues = {};

/** Named charts keep overrides in preferences; scratch tabs keep their own. */
export function overridesFor(tab: Tab, preferences: Preferences): OptionValues {
  return (tab.path ? preferences.chartOverrides[tab.path] : tab.overrides) ?? NO_OVERRIDES;
}

/** Chart defaults (minus what front matter owns), then the chart's overrides. */
export function mergeCompileOptions(
  source: string,
  defaults: OptionValues,
  overrides: OptionValues = NO_OVERRIDES,
): OptionValues {
  const merged: OptionValues = { ...defaults };
  const frontMatter = parseFrontMatter(source);
  if (frontMatter.present) {
    for (const key of FRONT_MATTER_OPTIONS) {
      if (frontMatter.fields[key] !== undefined) delete merged[key];
    }
  }
  return { ...merged, ...overrides };
}

export function compileOptionsFor(tab: Tab, preferences: Preferences): OptionValues {
  return mergeCompileOptions(tab.source, preferences.chartDefaults, overridesFor(tab, preferences));
}

export function useChartOptions(
  { activeTab, currentTab, patchTab }: TabsState,
  { preferences, preferencesRef, updatePreferences }: PreferencesState,
) {
  const options = activeTab ? overridesFor(activeTab, preferences) : NO_OVERRIDES;
  const activeSource = activeTab?.source ?? null;
  // Not keyed on the tab itself: a save replaces that and must not recompile.
  const compileOptions = useMemo(
    () => mergeCompileOptions(activeSource ?? "", preferences.chartDefaults, options),
    [activeSource, options, preferences.chartDefaults],
  );

  const writeActiveOverrides = useCallback(
    (mutate: (current: OptionValues) => OptionValues) => {
      const tab = currentTab();
      if (!tab) return;
      const next = mutate(overridesFor(tab, preferencesRef.current));
      if (tab.path) {
        updatePreferences({
          chartOverrides: { ...preferencesRef.current.chartOverrides, [tab.path]: next },
        });
      } else {
        patchTab(tab.id, { overrides: next });
      }
    },
    [currentTab, patchTab, preferencesRef, updatePreferences],
  );

  const setOptions = useCallback(
    (values: OptionValues) => writeActiveOverrides((current) => ({ ...current, ...values })),
    [writeActiveOverrides],
  );

  const setOption = useCallback(
    (name: string, value: unknown) => setOptions({ [name]: value }),
    [setOptions],
  );

  const resetChartOverrides = useCallback(
    (names?: string[]) => {
      writeActiveOverrides((current) => {
        if (!names) return {};
        const next = { ...current };
        for (const name of names) delete next[name];
        return next;
      });
    },
    [writeActiveOverrides],
  );

  const resetOption = useCallback(
    (name: string) => resetChartOverrides([name]),
    [resetChartOverrides],
  );

  const resetAllChartOverrides = useCallback(
    () => resetChartOverrides(),
    [resetChartOverrides],
  );

  return {
    options, compileOptions, setOption, setOptions, resetOption,
    resetChartOverrides, resetAllChartOverrides,
  };
}

export function useCompile(
  ready: boolean,
  { activeTab, activeId, currentTab }: TabsState,
  { preferences, preferencesRef }: PreferencesState,
  compileOptions: OptionValues,
  { narrow, singlePane }: { narrow: boolean; singlePane: "editor" | "preview" | null },
  toast: ShowToast,
) {
  const [effective, setEffective] = useState<EffectiveOptionsResponse | null>(null);
  const [tokens, setTokens] = useState<TokenLine[]>([]);
  const [compile, setCompile] = useState<CompileResult | null>(null);
  const [compileStatus, setCompileStatus] = useState<CompileStatus>("idle");
  const [compileError, setCompileError] = useState<string | null>(null);
  const [staleSince, setStaleSince] = useState<number | null>(null);
  const [compiledSnapshot, setCompiledSnapshot] = useState<{
    tabId: string;
    source: string;
    options: string;
  } | null>(null);
  const [pdf, setPdf] = useState<ArrayBuffer | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const seqRef = useRef(0);
  const optionsRef = useRef(compileOptions);
  const compileRef = useRef(compile);

  useEffect(() => {
    compileRef.current = compile;
  }, [compile]);
  useEffect(() => {
    optionsRef.current = compileOptions;
  }, [compileOptions]);

  const activeSource = activeTab?.source ?? null;
  const optionsKey = JSON.stringify(compileOptions);
  const outOfDate = Boolean(
    activeTab &&
      (!compiledSnapshot ||
        compiledSnapshot.tabId !== activeTab.id ||
        compiledSnapshot.source !== activeTab.source ||
        compiledSnapshot.options !== optionsKey),
  );

  const clearPreview = useCallback(() => {
    setCompile(null);
    setPdf(null);
  }, []);

  const compileNow = useCallback(async () => {
    const tab = currentTab();
    if (!tab) return;
    const source = tab.source;
    const opts = optionsRef.current;
    const seq = ++seqRef.current;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setCompileStatus("compiling");
    setCompileError(null);
    try {
      const result = await api.compile(source, opts, controller.signal);
      if (seq !== seqRef.current) return;
      if (!result.ok) {
        const message = result.error || "Compilation failed";
        setCompileStatus(compileRef.current ? "stale" : "error");
        setCompileError(message);
        setStaleSince(Date.now());
        return;
      }
      setCompile(result);
      setCompileStatus("ok");
      setStaleSince(null);
      setCompileError(null);
      setCompiledSnapshot({ tabId: tab.id, source, options: JSON.stringify(opts) });
      try {
        if (!result.pdf_base64) throw new Error("PDF missing from compile response");
        setPdf(Uint8Array.from(atob(result.pdf_base64), (char) => char.charCodeAt(0)).buffer);
      } catch (error) {
        if ((error as Error).name === "AbortError" || seq !== seqRef.current) return;
        setCompileStatus("stale");
        setCompileError("PDF preview unavailable; showing the previous page");
        setStaleSince(Date.now());
        toast("PDF preview unavailable; showing the previous page", "warn");
      }
      try {
        const eff = await api.effectiveOptions(
          source,
          overridesFor(tab, preferencesRef.current),
        );
        if (seq === seqRef.current) setEffective(eff);
      } catch {
        /* provenance is optional */
      }
    } catch (error) {
      if ((error as Error).name === "AbortError" || seq !== seqRef.current) return;
      const message = error instanceof Error ? error.message : String(error);
      setCompileStatus(compileRef.current ? "stale" : "error");
      setCompileError(message);
      setStaleSince(Date.now());
    }
  }, [currentTab, preferencesRef, toast]);

  // Narrow layouts show one pane at a time; refresh the preview when the user
  // switches to it and auto compile is on.
  useEffect(() => {
    if (!narrow || singlePane !== "preview") return;
    if (!preferences.autoCompile || !outOfDate) return;
    void compileNow();
  }, [narrow, singlePane, preferences.autoCompile, outOfDate, compileNow]);

  // Schedule compile when source/options change. Auto compile off means no
  // request while typing; toolbar option changes still refresh the preview.
  useEffect(() => {
    if (!ready || !activeId || activeSource === null || !preferences.autoCompile) return;
    const timer = window.setTimeout(
      () => void compileNow(),
      preferences.autoCompileDelayMs,
    );
    return () => window.clearTimeout(timer);
  }, [
    activeSource,
    activeId,
    optionsKey,
    ready,
    preferences.autoCompile,
    preferences.autoCompileDelayMs,
    compileNow,
  ]);

  useEffect(() => {
    if (!ready || !activeId || preferences.autoCompile) return;
    const timer = window.setTimeout(() => void compileNow(), 60);
    return () => window.clearTimeout(timer);
    // Only option changes trigger this effect; source edits must not.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [optionsKey, ready]);

  // tokens for highlighting (separate, cheaper request)
  const tokensFetch = useMemo(
    () =>
      debounce(180, (source: string, controller: AbortController) => {
        api
          .tokens(source, controller.signal)
          .then((data) => setTokens(data.lines))
          .catch(() => {
            /* keep the previous tokens */
          });
      }),
    [],
  );

  useEffect(() => {
    if (!activeTab || !preferences.syntaxHighlighting) {
      setTokens([]);
      return;
    }
    const controller = new AbortController();
    tokensFetch(activeTab.source, controller);
    return () => {
      tokensFetch.cancel();
      controller.abort();
    };
  }, [activeTab, tokensFetch, preferences.syntaxHighlighting]);

  return {
    effective, setEffective, tokens, compile, compileStatus, compileError,
    staleSince, outOfDate, pdf, compileNow, clearPreview,
  };
}
