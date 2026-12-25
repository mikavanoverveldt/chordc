import { useCallback, useEffect, useRef, useState } from "react";
import type { Tab } from "../app/types";
import { useEditor } from "../app/store";
import { CodeMirrorEditor } from "../editor/CodeMirrorEditor";
import { InsertSheet, SourceContextMenu } from "./SourceContextMenu";
import { DiagramEditor } from "./DiagramEditor";
import { mayBeChord } from "../lib/defineDiagram";
import { KeyRow } from "../editor/KeyRow";
import { useTouch } from "../lib/touch";
import { describeDraftAge } from "../autosave/autosave";

function Welcome() {
  const editor = useEditor();
  return (
    <div className="chart-start" data-testid="welcome">
      <div className="chart-start-page">
        <h1>Write a chord sheet</h1>
        <p>
          Plain text in, clean PDF out. The preview recompiles as you type; warnings keep the
          last good page and point at the exact line.
        </p>
        <pre className="chart-start-example" aria-label="Example source">{": Verse\nC G Am F"}</pre>
        <div className="chart-start-actions">
          <button type="button" className="button primary" onClick={() => editor.setNewChartOpen(true)}>
            New chart
          </button>
          <button type="button" className="button" onClick={() => editor.setOptionsOpen(true)}>
            App settings
          </button>
        </div>
      </div>
    </div>
  );
}

/** Drafts already announced, so switching back to a tab does not replay the entrance. */
const announced = new Set<string>();

/** Floats over the editor, so showing and dismissing it never moves the text. */
function DraftBanner({ tab }: { tab: Tab }) {
  const editor = useEditor();
  const [enter] = useState(() => !announced.has(tab.id));
  const open = Boolean(tab.recovered);
  useEffect(() => {
    if (open) announced.add(tab.id);
  }, [open, tab.id]);
  // The wording is kept while the banner fades out.
  const message = useRef("");
  if (open) {
    message.current = tab.draftSavedAt
      ? `Recovered an unsaved draft saved ${describeDraftAge(tab.draftSavedAt)}.`
      : "Recovered an unsaved draft from your last session.";
  }
  if (!message.current) return null;
  return (
    <div className={`draft-banner${enter ? " is-new" : ""}${open ? "" : " is-closed"}`} role="status">
      <span>{message.current}</span>
      <button type="button" className="button small" onClick={() => editor.acknowledgeRecovery(tab.id)}>
        Keep
      </button>
      {tab.path !== null && (
        <button type="button" className="button small" onClick={() => editor.discardDraft(tab.id)}>
          Discard
        </button>
      )}
    </div>
  );
}

export function EditorPane() {
  const editor = useEditor();
  const tab = editor.activeTab;
  const [contextMenu, setContextMenu] = useState<{ x: number; y: number } | null>(null);
  const touch = useTouch();
  const [typing, setTyping] = useState(false);
  const [insertOpen, setInsertOpen] = useState(false);
  // A removed editor sends no blur, so look again when the chart changes.
  useEffect(() => {
    setTyping(Boolean(document.activeElement?.classList.contains("cm-content")));
    setInsertOpen(false);
    setDiagram(null);
  }, [tab?.id]);
  const problems =
    touch && tab
      ? (editor.compile?.diagnostics ?? []).filter((item) => item.line === editor.activeLine)
      : [];
  const [diagram, setDiagram] = useState<{ line: number; column: number } | null>(null);
  const closeDiagram = useCallback(() => setDiagram(null), []);
  /** "Edit diagram…", offered while the cursor is on a chord. */
  const editDiagram = () => {
    const handle = editor.editorRef.current;
    if (!handle) return undefined;
    const line = handle.getCursorLine();
    const column = handle.getCursorColumn();
    const text = handle.getValue().split("\n")[line - 1] ?? "";
    if (!mayBeChord(text, editor.tokens, line, column)) return undefined;
    return () => setDiagram({ line, column });
  };

  return (
    <section
      className="editor-pane"
      aria-label="Source editor"
      onFocus={(event) => touch && setTyping(event.target.classList.contains("cm-content"))}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setTyping(false);
      }}
    >
      {tab ? (
        <>
          <DraftBanner key={tab.id} tab={tab} />
          <div
            className="editor-body"
            onContextMenu={(event) => {
              // Long press belongs to the phone: selection and paste.
              if (touch) return;
              event.preventDefault();
              editor.editorRef.current?.placeCursorAt(event.clientX, event.clientY);
              setContextMenu({ x: event.clientX, y: event.clientY });
            }}
          >
            {/* A key per tab gives each chart its own editor state and history. */}
            <CodeMirrorEditor key={tab.id} />
          </div>
          {problems.length > 0 && (
            <div className="caret-diag" role="status">
              {problems.map((item) => item.message).join(" · ")}
            </div>
          )}
          {touch && typing && <KeyRow onInsertMenu={() => setInsertOpen(true)} />}
          {insertOpen && (
            <InsertSheet onClose={() => setInsertOpen(false)} onEditDiagram={editDiagram()} />
          )}
          {contextMenu && (
            <SourceContextMenu
              x={contextMenu.x}
              y={contextMenu.y}
              onClose={() => setContextMenu(null)}
              onEditDiagram={editDiagram()}
            />
          )}
          {diagram && <DiagramEditor key={tab.id} {...diagram} onClose={closeDiagram} />}
        </>
      ) : (
        <div className="editor-body">
          <Welcome />
        </div>
      )}
    </section>
  );
}
