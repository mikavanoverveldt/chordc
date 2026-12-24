import { useEffect, useRef, useState } from "react";
import { SheetOptions } from "./SheetOptions";
import { useEditor } from "../app/store";
import { useTouch } from "../lib/touch";
import { ExportMenu } from "./ExportMenu";
import { AlertIcon, CheckIcon, SettingsIcon, PageIcon, PlayIcon } from "./icons";
import { SidebarButton } from "./SidebarButton";
import { TabBar } from "./TabBar";

export function TopBar({
  onHome,
  onView,
}: {
  onHome?: () => void;
  onView?: (path: string) => void;
}) {
  const editor = useEditor();
  const touch = useTouch();
  const tab = editor.activeTab;
  const [sheetOpen, setSheetOpen] = useState(false);
  const deleted = tab?.conflict?.revision === null;
  const status = editor.compileStatus;
  const compiling = status === "compiling";
  const failed = status === "error" || status === "stale";
  // "Done" is shown only for a clicked compile; auto compile would flash it all day.
  const clicked = useRef(false);
  const [done, setDone] = useState(false);
  useEffect(() => {
    if (status === "compiling") return setDone(false);
    if (clicked.current && status === "ok") setDone(true);
    clicked.current = false;
  }, [status]);
  useEffect(() => {
    if (!done) return;
    const timer = window.setTimeout(() => setDone(false), 1400);
    return () => window.clearTimeout(timer);
  }, [done]);

  return (
    <header className="topbar">
      <div className="topbar-lead">
      <button
        type="button"
        className="brand brand-button"
        aria-label="Open chart library"
        title="Back to library"
        onClick={onHome}
        disabled={!onHome}
        data-testid="topbar-home"
      >
        <span className="brand-word">chordc</span>
        {touch && (
          <svg className="brand-home" viewBox="0 0 16 16" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" aria-hidden="true">
            <path d="M2 7.5 8 2.5l6 5M3.5 6.5v7h3.5v-4h2v4h3.5v-7" />
          </svg>
        )}
      </button>
      <SidebarButton open={editor.sidebarOpen} what="file sidebar" onClick={editor.toggleSidebar} />
      </div>

      <TabBar />

      <div className="topbar-actions">
        {/* Shown only while the keyboard is up; the press must not take focus from the text. */}
        {touch && tab && editor.preferences.autosave !== "file" && (
          <button
            type="button"
            className="button kb-only"
            disabled={!editor.isDirty(tab) || editor.saveState === "saving"}
            onPointerDown={(event) => event.preventDefault()}
            onClick={() => void editor.save()}
          >
            Save
          </button>
        )}
        {touch && tab && editor.narrow && (
          <button
            type="button"
            className="button kb-only"
            onPointerDown={(event) => event.preventDefault()}
            onClick={() => {
              (document.activeElement as HTMLElement | null)?.blur();
              editor.setSinglePane("preview");
            }}
          >
            Preview
          </button>
        )}
        <button
          type="button"
          className="button view-sheet-button"
          disabled={!tab?.path || deleted || !onView}
          onClick={() => tab?.path && onView?.(tab.path)}
          title={
            deleted ? "This file was deleted" : tab?.path ? "View the finished sheet" : "Save the chart to view its sheet"
          }
          data-testid="topbar-view"
        >
          View sheet
        </button>
        <button
          type="button"
          className={`button compile-button ${
            editor.outOfDate && !editor.preferences.autoCompile ? "primary" : ""
          } ${compiling ? "is-compiling" : done ? "is-done" : failed ? "is-failed" : ""}`}
          onClick={() => {
            clicked.current = true;
            void editor.compileNow();
          }}
          disabled={!tab}
          aria-busy={compiling}
          title={failed ? "Compile failed. Compile again (Ctrl+Enter)" : "Compile (Ctrl+Enter)"}
          data-testid="compile-button"
        >
          {/* Icons and labels are stacked, so a state change never moves anything. */}
          <span className="compile-icon" aria-hidden="true">
            <PlayIcon />
            <span className="spinner" />
            <CheckIcon />
            <AlertIcon />
          </span>
          <span className="button-label compile-label">
            <span>Compile</span>
            <span>Compiling…</span>
          </span>
          {editor.outOfDate && !editor.preferences.autoCompile && (
            <span className="compile-dot" aria-label="Preview is out of date" />
          )}
        </button>

        <button type="button" className="button sheet-options-button" disabled={!tab} onClick={() => setSheetOpen(true)} title="Sheet options">
          <PageIcon />
          <span className="button-label">Sheet options</span>
        </button>
        <SheetOptions open={sheetOpen} onClose={() => setSheetOpen(false)} />
        <ExportMenu />

        <button
          type="button"
          className="button topbar-settings"
          onClick={() => editor.setOptionsOpen(true)}
          aria-label="Options"
          title="Options (Ctrl+,)"
          data-testid="open-options"
        >
          <SettingsIcon />
        </button>
      </div>
    </header>
  );
}
