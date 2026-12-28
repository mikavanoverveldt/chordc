import { useCallback, useEffect, useRef, useState } from "react";
import { useEditor } from "../app/store";
import { useBackClose } from "../lib/backClose";
import { useTouch } from "../lib/touch";
import { Sidebar } from "./Sidebar";
import { EditorPane } from "./EditorPane";
import { Preview } from "./Preview";
import { DemoBar } from "./DemoBar";
import {
  SPLIT_DEFAULT_PCT,
  clampSplitPct,
  splitBounds,
  splitPctFromX,
} from "../lib/split";

export function SplitView() {
  const editor = useEditor();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [width, setWidth] = useState(0);

  useEffect(() => {
    const node = containerRef.current;
    if (!node) return;
    setWidth(node.getBoundingClientRect().width);
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver((entries) => {
      const rect = entries[0]?.contentRect;
      if (rect) setWidth(rect.width);
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  // By finger the sidebar of a narrow screen is a drawer: backdrop, Back and its dialogs close it.
  const drawer = useTouch() && editor.narrow && editor.sidebarOpen;
  const { toggleSidebar, newChartOpen, demosOpen } = editor;
  useBackClose(drawer, toggleSidebar);
  useEffect(() => {
    if (drawer && (newChartOpen || demosOpen)) toggleSidebar();
  }, [drawer, newChartOpen, demosOpen, toggleSidebar]);

  const bounds = splitBounds(width);
  const apply = useCallback(
    (pct: number) => editor.setSplitPct(clampSplitPct(pct, width)),
    [editor, width],
  );

  // Keep the saved percentage inside the pixel minimum when the layout narrows.
  const { setSplitPct, splitPct: splitValue } = editor;
  useEffect(() => {
    if (width <= 0) return;
    const clamped = clampSplitPct(splitValue, width);
    if (clamped !== splitValue) setSplitPct(clamped);
  }, [width, splitValue, setSplitPct]);

  const move = useCallback(
    (clientX: number) => {
      const rect = containerRef.current?.getBoundingClientRect();
      if (!rect || rect.width <= 0) return;
      editor.setSplitPct(splitPctFromX(clientX, rect));
    },
    [editor],
  );

  const startDrag = (event: React.PointerEvent<HTMLDivElement>) => {
    if (event.button !== 0 && event.pointerType === "mouse") return;
    event.preventDefault();
    setDragging(true);
    const target = event.currentTarget;
    target.setPointerCapture(event.pointerId);
    const onMove = (moveEvent: PointerEvent) => move(moveEvent.clientX);
    const onUp = () => {
      setDragging(false);
      target.removeEventListener("pointermove", onMove);
      target.removeEventListener("pointerup", onUp);
      target.removeEventListener("pointercancel", onUp);
      target.removeEventListener("lostpointercapture", onUp);
      if (target.hasPointerCapture(event.pointerId)) {
        target.releasePointerCapture(event.pointerId);
      }
    };
    target.addEventListener("pointermove", onMove);
    target.addEventListener("pointerup", onUp);
    target.addEventListener("pointercancel", onUp);
    target.addEventListener("lostpointercapture", onUp);
  };

  const mode = editor.singlePane ?? "split";
  const showEditor = mode !== "preview";
  const showPreview = mode !== "editor";
  const sidebar = editor.sidebarOpen;

  return (
    <div className={`workspace ${sidebar ? "with-sidebar" : ""}`}>
      {sidebar && <Sidebar />}
      {drawer && (
        <button type="button" className="drawer-backdrop" aria-label="Close file sidebar" onClick={toggleSidebar} />
      )}
      <div className="workspace-main">
      {editor.narrow && (
        <div className="pane-tabs" role="tablist" aria-label="Source and preview">
          <button
            type="button"
            role="tab"
            id="pane-tab-source"
            aria-selected={mode !== "preview"}
            className={`pane-tab ${mode !== "preview" ? "is-active" : ""}`}
            onClick={() => editor.setSinglePane("editor")}
          >
            Source
          </button>
          <button
            type="button"
            role="tab"
            id="pane-tab-preview"
            aria-selected={mode === "preview"}
            className={`pane-tab ${mode === "preview" ? "is-active" : ""}`}
            onClick={() => editor.setSinglePane("preview")}
          >
            Preview
            {editor.outOfDate && !editor.preferences.autoCompile && (
              <span className="pane-tab-dot" aria-label="Preview is out of date" />
            )}
          </button>
        </div>
      )}
      <DemoBar />
      <div
        ref={containerRef}
        className={`split split-${mode} ${dragging ? "is-dragging" : ""}`}
        style={
          mode === "split"
            ? { gridTemplateColumns: `${editor.splitPct}% 1px minmax(0, 1fr)` }
            : undefined
        }
      >
        {showEditor && <EditorPane />}
        {mode === "split" && (
          <div
            className="split-handle"
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize editor and preview"
            aria-valuenow={Math.round(editor.splitPct)}
            aria-valuemin={bounds.min}
            aria-valuemax={bounds.max}
            tabIndex={0}
            title="Drag to resize. Double-click to reset."
            onPointerDown={startDrag}
            onDoubleClick={() => apply(SPLIT_DEFAULT_PCT)}
            onKeyDown={(event) => {
              const step = event.shiftKey ? 10 : 2;
              if (event.key === "ArrowLeft") {
                event.preventDefault();
                apply(editor.splitPct - step);
              } else if (event.key === "ArrowRight") {
                event.preventDefault();
                apply(editor.splitPct + step);
              } else if (event.key === "Home") {
                event.preventDefault();
                apply(SPLIT_DEFAULT_PCT);
              } else if (event.key === "End") {
                event.preventDefault();
                apply(bounds.max);
              }
            }}
          >
          </div>
        )}
        {showPreview && <Preview />}
      </div>
      </div>
    </div>
  );
}
