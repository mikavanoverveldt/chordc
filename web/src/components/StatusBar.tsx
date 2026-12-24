import { useRef } from "react";
import { useEditor } from "../app/store";
import { useTouch } from "../lib/touch";
import { diagnosticRanges } from "../editor/decorations";
import { describeDraftAge } from "../autosave/autosave";
import { formatMs } from "../lib/utils";
import { frontMatterLineCount } from "../lib/frontmatter";
import { AlertIcon, CheckIcon } from "./icons";

/**
 * One-line application status bar.
 *
 * State (compile result, problems) sits on the left; caret line, save state and
 * the autosave setting on the right.
 */
export function StatusBar() {
  const editor = useEditor();
  const touch = useTouch();
  const tab = editor.activeTab;
  const status = editor.compileStatus;
  const diagnostics = editor.compile?.diagnostics ?? [];
  const metadataLines = frontMatterLineCount(tab?.source ?? "");
  const warnings = diagnostics.filter((item) => item.severity === "warning").length;
  const errors = diagnostics.filter((item) => item.severity === "error").length;

  const problemRef = useRef(0);
  /** Each press goes to the following problem, in reading order. */
  const nextProblem = () => {
    const sorted = [...diagnostics].sort((a, b) => a.line - b.line || a.column - b.column);
    const problem = sorted[problemRef.current++ % sorted.length];
    const lines = (tab?.source ?? "").split("\n");
    const [range] = diagnosticRanges([problem], lines);
    const shown = problem.line - metadataLines;
    const action = problem.fix && { label: "Fix", run: () => editor.editorRef.current?.fixLine(problem.line) };
    editor.toast(
      shown > 0 ? `Line ${shown}: ${problem.message}` : problem.message,
      problem.severity === "error" ? "error" : "warn",
      ...(action ? [action] : []),
    );
    if (!range) return;
    const go = () => editor.jumpToLine(problem.line, problem.column, range.to - range.from);
    // In preview-only layout the editor has to be mounted before it can be moved.
    if (editor.singlePane === "preview") {
      editor.setSinglePane("editor");
      window.setTimeout(go, 50);
    } else go();
  };

  const statusLabel =
    status === "compiling"
      ? "Compiling…"
      : status === "stale"
        ? "Preview is stale — the last good page is shown"
        : status === "error"
          ? "Compile failed"
          : editor.compile
            ? `Compiled in ${formatMs(editor.compile.duration_ms)}`
            : "Ready";

  const draftAt = tab ? editor.lastDraftAt[tab.id] ?? tab.draftSavedAt : undefined;
  const saveAt = tab?.savedAt;
  const fileMode = editor.inDrive ? "Autosave: Drive" : "Autosave: file";
  const autosaveNote =
    editor.preferences.autosave === "off"
      ? "Autosave: off"
      : editor.preferences.autosave === "draft"
        ? draftAt
          ? `Autosave: draft · draft saved ${describeDraftAge(draftAt)}`
          : "Autosave: draft"
        : editor.saveState === "saving"
          ? `${fileMode} · saving…`
          : saveAt
            ? `${fileMode} · saved ${describeDraftAge(saveAt)}`
            : fileMode;

  const saving = editor.saveState === "saving";
  // A tab with no file and no unsaved work (the untouched sample) is not "Saved".
  const save = !tab || (tab.path === null && !editor.isDirty(tab))
    ? null
    : saving
      ? { kind: "saving", label: editor.inDrive ? "Saving to Drive…" : "Saving…" }
      : tab.conflict
        ? { kind: "conflict", label: "Not saved: conflict" }
        : editor.isDirty(tab)
          ? { kind: "dirty", label: "Unsaved changes" }
          : {
              kind: editor.saveState === "saved" ? "saved just-saved" : "saved",
              label: editor.inDrive ? "Saved to Drive" : "Saved",
            };

  return (
    <footer className="statusbar" data-testid="statusbar" data-feature="F-06">
      <span className={`status-compile is-${status}`}>
        {(status === "error" || status === "stale") && <AlertIcon />}
        <span>{statusLabel}</span>
      </span>
      {diagnostics.length > 0 && (
        <button
          type="button"
          className={`status-problems ${errors ? "has-errors" : warnings ? "has-warnings" : ""}`}
          onClick={nextProblem}
          title="Go to the next problem"
        >
          <AlertIcon />
          {touch && editor.narrow ? (
            <>
              <span aria-hidden="true">{errors} · {warnings}</span>
              <span className="sr-only">{errors} errors, {warnings} warnings</span>
            </>
          ) : (
            <>{errors} error{errors === 1 ? "" : "s"}, {warnings} warning{warnings === 1 ? "" : "s"}</>
          )}
        </button>
      )}
      <span className="status-spacer" />
      {tab && (
        <span className="status-line">
          {editor.activeLine <= metadataLines ? "Metadata" : `Ln ${editor.activeLine - metadataLines}`}
        </span>
      )}
      {/* No Ctrl+S on a phone: offer Save whenever autosave leaves the file behind. */}
      {tab && (editor.preferences.autosave === "off" ||
        (touch && editor.preferences.autosave !== "file" && editor.isDirty(tab))) && (
        <button
          type="button"
          className="status-save"
          onClick={() => void editor.save()}
          disabled={saving}
          title="Save (Ctrl+S)"
          data-testid="status-save"
        >
          Save
        </button>
      )}
      <span className={`status-state ${save ? `is-${save.kind}` : ""}`} role="status">
        {save?.kind.startsWith("saved") && <CheckIcon />}
        {save?.kind === "dirty" && <span className="tab-unsaved" aria-hidden="true" />}
        {save?.kind === "conflict" && <AlertIcon />}
        {save?.label}
      </span>
      <button
        type="button"
        className="status-link"
        onClick={() => editor.setOptionsOpen(true)}
        title="Open App settings: Compile and save"
      >
        {autosaveNote}
      </button>
    </footer>
  );
}
