/** The editor context: composes the hooks in this folder into one value. */
import {
  createContext,
  useCallback,
  useContext,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api } from "../api/client";
import { applyFrontMatter, parseFrontMatter } from "../lib/frontmatter";
import { fileStem, uniqueName } from "../lib/utils";
import type { CompileResult, EffectiveOptionsResponse, OptionValues, TokenLine, TreeResponse, Vocabulary } from "../api/types";
import type { PreferenceIssue, Preferences } from "../preferences/schema";
import { useBootstrap } from "./bootstrap";
import { compileOptionsFor, useChartOptions, useCompile } from "./compile";
import { useDisk } from "./disk";
import { useDrive, type DriveState } from "./drive";
import { useFiles } from "./files";
import type { Demo } from "../lib/demos";
import { useLayout } from "./layout";
import { usePreferences } from "./preferences";
import { useSaving } from "./saving";
import { isDirty, makeTab, useDraftAutosave, useTabs } from "./tabs";
import { useRetag } from "./tags";
import { useToasts } from "./toasts";
import type { CompileStatus, EditorHandle, Tab, Toast, ToastKind } from "./types";

export { NEW_CHART } from "./tabs";

export interface EditorContextValue extends DriveState {
  ready: boolean;
  fatal: string | null;
  fatalStatus: number;
  retry: () => void;
  tree: TreeResponse | null;
  vocabulary: Vocabulary | null;
  tabs: Tab[];
  activeTab: Tab | null;
  activeId: string | null;
  options: OptionValues;
  /** Defaults merged with the active chart overrides for compile/export. */
  compileOptions: OptionValues;
  effective: EffectiveOptionsResponse | null;
  tokens: TokenLine[];
  compile: CompileResult | null;
  compileStatus: CompileStatus;
  compileError: string | null;
  staleSince: number | null;
  outOfDate: boolean;
  pdf: ArrayBuffer | null;
  activeLine: number;
  preferences: Preferences;
  preferenceIssues: PreferenceIssue[];
  preferencesPath: string;
  setPreferences: (next: Preferences) => void;
  updatePreferences: (patch: Partial<Preferences>) => void;
  resetPreferences: () => void;
  sidebarOpen: boolean;
  splitPct: number;
  singlePane: "editor" | "preview" | null;
  narrow: boolean;
  optionsOpen: boolean;
  /** Open New chart dialog; `folder` is where the sidebar asked for the chart. */
  newChartOpen: boolean | { folder: string };
  demosOpen: boolean;
  /** Last explicit jump target, used to scroll the preview once. */
  previewJump: { line: number; seq: number } | null;
  saveState: "idle" | "saving" | "saved";
  /** Last local draft write per tab id, for the status bar. */
  lastDraftAt: Record<string, number>;
  toasts: Toast[];
  seenWelcome: boolean;
  editorRef: React.RefObject<EditorHandle | null>;
  isDirty: (tab?: Tab | null) => boolean;
  setSource: (source: string) => void;
  setActiveLine: (line: number) => void;
  setOption: (name: string, value: unknown) => void;
  setOptions: (values: OptionValues) => void;
  setEffective: (value: EffectiveOptionsResponse | null) => void;
  resetOption: (name: string) => void;
  resetChartOverrides: (names?: string[]) => void;
  resetAllChartOverrides: () => void;
  setChartDefault: (name: string, value: unknown) => void;
  resetChartDefault: (name: string) => void;
  resetChartDefaults: (names?: string[]) => void;
  toggleSidebar: () => void;
  setSplitPct: (value: number) => void;
  setSinglePane: (pane: "editor" | "preview" | null) => void;
  setOptionsOpen: (open: boolean) => void;
  setNewChartOpen: (open: boolean | { folder: string }) => void;
  setDemosOpen: (open: boolean) => void;
  openFile: (path: string) => Promise<boolean>;
  newTab: (source?: string, name?: string, folder?: string) => void;
  /** `step`: an untouched demo sheet in front makes way, and the other starts at the top. */
  openDemo: (demo: Demo, step?: boolean) => boolean;
  closeTab: (id: string, force?: boolean) => void;
  activateTab: (id: string) => void;
  save: () => Promise<void>;
  saveAs: (name?: string) => Promise<void>;
  /** Choices for the active tab's `conflict` (see ConflictDialog). */
  saveMineAsCopy: () => Promise<void>;
  takeDiskVersion: () => Promise<void>;
  overwriteDisk: () => Promise<void>;
  saveDeletedAgain: () => Promise<void>;
  dismissConflict: () => void;
  /** For beforeunload: flushes drafts, true when leaving would lose work. */
  shouldWarnOnUnload: () => boolean;
  refreshTree: (silent?: boolean) => Promise<void>;
  createEntry: (name: string, source?: string, folder?: boolean) => Promise<void>;
  /** `refresh` gets the new path and replaces the tree reload. */
  renameEntry: (path: string, refresh?: (renamed: string) => Promise<void>) => Promise<void>;
  /** `refresh` replaces the tree reload after the delete and after its Undo. */
  deleteEntry: (path: string, refresh?: () => Promise<void>) => Promise<void>;
  /** Give a titled chart a new title and a matching file name. */
  retitle: (path: string, title: string) => Promise<{ path: string; tabOnly: boolean }>;
  /** Add and remove a chart's tags; resolves to what changed. */
  retag: ReturnType<typeof useRetag>;
  /** Update the paths of open tabs and chart overrides after a server move. */
  followPaths: (moves: Array<{ from: string; to: string }>) => void;
  /** Close deleted paths; tabs edited since the delete was `confirmed` stay open. */
  forgetPaths: (paths: string[], confirmed: Tab[]) => void;
  compileNow: () => Promise<void>;
  jumpToLine: (line: number, column?: number, length?: number) => void;
  applySource: (source: string, message?: string) => void;
  insertText: (text: string) => void;
  toast: (message: string, kind?: ToastKind, action?: Toast["action"]) => string;
  dismissToast: (id: string) => void;
  acknowledgeRecovery: (id: string) => void;
  discardDraft: (id: string) => void;
  setSeenWelcome: () => void;
}

const EditorContext = createContext<EditorContextValue | null>(null);

export function useEditor(): EditorContextValue {
  const value = useContext(EditorContext);
  if (!value) throw new Error("useEditor must be used inside EditorProvider");
  return value;
}

export function EditorProvider({ children }: { children: ReactNode }) {
  // Call order is effect order: tabs and preferences sync their refs first.
  const toasts = useToasts();
  const { toast } = toasts;
  const prefs = usePreferences(toast);
  const tabs = useTabs(toast);
  const server = useBootstrap(tabs, prefs, toast);
  const { ready } = server;
  const drafts = useDraftAutosave(tabs, ready, server.tree, prefs.preferences, toast);
  const layout = useLayout(ready, prefs);
  const chart = useChartOptions(tabs, prefs);
  const compiler = useCompile(ready, tabs, prefs, chart.compileOptions, layout, toast);
  const inDrive = server.tree?.storage === "drive";
  const files = useFiles(tabs, prefs, server.setTree, compiler.clearPreview, toast, server.tree);
  const saving = useSaving(ready, tabs, prefs, files.refreshTree, toast, inDrive);
  const disk = useDisk(ready, tabs, saving, toast, inDrive);
  const drive = useDrive(ready, server.tree, tabs, files, toast);

  const { closeTab: dropTab } = files;
  const { pdfOnClose } = saving;
  const { tabsRef } = tabs;
  const closeTab = useCallback(
    (id: string, force?: boolean) => {
      const tab = tabsRef.current.find((item) => item.id === id);
      dropTab(id, force);
      if (tab && !tabsRef.current.some((item) => item.id === id)) pdfOnClose(tab);
    },
    [dropTab, pdfOnClose, tabsRef],
  );

  // -- rename by title ------------------------------------------------
  const { inTurn } = saving;
  const { followPaths } = files;
  const { patchTab } = tabs;
  const { preferencesRef } = prefs;
  /**
   * Only the title line changes, on disk and in an open tab, so unsaved text
   * stays unsaved.  A conflicted tab keeps the disk file's text as it is.
   */
  const retitle = useCallback(
    (from: string, title: string) =>
      inTurn(async () => {
        await api.settled();
        const file = await api.readFile(from);
        const cut = from.lastIndexOf("/") + 1;
        const folder = from.slice(0, cut);
        const name = from.slice(cut);
        const extension = name.match(/\.[^.]+$/)?.[0] ?? "";
        // Characters no file system takes, and no leading (hidden) or trailing dot.
        const stem = title.replace(/[\\/:*?"<>|\p{Cc}]+/gu, "").replace(/^[.\s]+|[.\s]+$/g, "");
        let path = from;
        if (stem && stem.toLowerCase() !== fileStem(name).toLowerCase()) {
          const taken = (await api.tree()).entries
            .filter((entry) => entry.path !== from)
            .map((entry) => entry.path.toLowerCase());
          let free = stem;
          while (taken.includes(`${folder}${free}${extension}`.toLowerCase())) {
            free = fileStem(uniqueName([`${free}${extension}`], free, extension));
          }
          path = (await api.rename(from, folder + free + extension)).path;
          followPaths([{ from, to: path }]);
        }
        const find = () => tabsRef.current.find((tab) => tab.path === path);
        const tabOnly = Boolean(find()?.conflict);
        const next = applyFrontMatter(file.source, { title });
        let written: { revision: string } | undefined;
        const pdf = inDrive && preferencesRef.current.drivePdf;
        if (!tabOnly) {
          try {
            written = await api.writeFile(
              path,
              next,
              file.revision,
              ...(pdf
                ? [{
                    options: compileOptionsFor(
                      find() ?? makeTab(path, path, next),
                      preferencesRef.current,
                    ),
                    pdf: true as const,
                  }]
                : []),
            );
          } catch (error) {
            if (path !== from) {
              await api.rename(path, from);
              followPaths([{ from: path, to: from }]);
            }
            throw error;
          }
        }
        // Read again: text may have been typed while the file was written.
        const tab = find();
        if (tab) {
          const current = !tabOnly && tab.revision === file.revision;
          // A clean tab that is behind the disk just reloads at the next check.
          if (current || isDirty(tab)) {
            patchTab(tab.id, {
              source: applyFrontMatter(tab.source, { title }),
              ...(current && {
                savedSource: next,
                revision: written?.revision,
                pdfStale: inDrive && !pdf ? true : undefined,
              }),
            });
          }
        }
        return { path, tabOnly };
      }),
    [followPaths, inDrive, inTurn, patchTab, preferencesRef, tabsRef],
  );

  const retag = useRetag(inTurn, tabs);

  // -- source pane ----------------------------------------------------
  const [activeLine, setActiveLine] = useState(1);
  /** Last explicit jump target, used to scroll the preview once. */
  const [previewJump, setPreviewJump] = useState<{ line: number; seq: number } | null>(null);
  const previewSeqRef = useRef(0);
  const editorRef = useRef<EditorHandle | null>(null);
  const { activeIdRef, setSource } = tabs;
  const { setSinglePane } = layout;

  const jumpToLine = useCallback(
    (line: number, column?: number, length?: number) => {
      editorRef.current?.jumpToLine(line, column, length);
      setPreviewJump({ line, seq: ++previewSeqRef.current });
      if (activeIdRef.current) {
        setSinglePane((pane) => (pane === "preview" ? "editor" : pane));
      }
    },
    [activeIdRef, setSinglePane],
  );

  const applySource = useCallback(
    (source: string, message?: string) => {
      if (editorRef.current) editorRef.current.replaceAll(source);
      else setSource(source);
      toast(message || "Source updated", "success");
    },
    [setSource, toast],
  );

  const insertText = useCallback((text: string) => {
    // The song map is a front-matter field: it cannot go at the caret.
    if (text.startsWith("map:")) {
      const source = editorRef.current?.getValue() ?? "";
      if (parseFrontMatter(source).fields.map) toast("This chart already has a song map", "success");
      else editorRef.current?.replaceAll(applyFrontMatter(source, { map: "auto" }));
      return;
    }
    editorRef.current?.insert(text);
  }, [toast]);

  // The hooks also return internals; EditorContextValue is the public surface.
  const value: EditorContextValue = {
    ...toasts,
    ...prefs,
    ...tabs,
    ...server,
    ...drafts,
    ...layout,
    ...chart,
    ...compiler,
    ...files,
    ...saving,
    ...disk,
    ...drive,
    closeTab,
    retitle,
    retag,
    activeLine,
    setActiveLine,
    previewJump,
    editorRef,
    jumpToLine,
    applySource,
    insertText,
  };

  return <EditorContext.Provider value={value}>{children}</EditorContext.Provider>;
}
