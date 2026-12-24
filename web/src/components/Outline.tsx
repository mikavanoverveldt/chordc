/** Ctrl+Shift+O: the chart's sections, to jump to, reorder or repeat. */
import { useCallback, useEffect, useState } from "react";
import { useEditor } from "../app/store";
import { OPEN_OUTLINE, barCount, duplicateSection, findSections, moveSection } from "../lib/outline";
import { ChevronDownIcon } from "./icons";
import { Modal } from "./Modal";

export function Outline() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const show = () => setOpen(true);
    const onKey = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || !event.shiftKey || event.altKey) return;
      if (event.key.toLowerCase() !== "o") return;
      event.preventDefault();
      if (!document.querySelector('[role="dialog"]:not([data-closing] *), dialog[open]')) show();
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener(OPEN_OUTLINE, show);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(OPEN_OUTLINE, show);
    };
  }, []);
  const close = useCallback(() => setOpen(false), []);
  return open ? <OutlineDialog onClose={close} /> : null;
}

function OutlineDialog({ onClose }: { onClose: () => void }) {
  const editor = useEditor();
  const source = editor.activeTab?.source ?? "";
  const sections = findSections(source);
  // Starts on the section the cursor is in.
  const [selected, setSelected] = useState(() =>
    Math.max(0, sections.filter((s) => s.start < editor.activeLine).length - 1),
  );
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [edited, setEdited] = useState(false);
  const words = query.trim().toLowerCase();
  const shown = sections.flatMap((section, index) =>
    section.title.toLowerCase().includes(words) ? [{ section, index }] : [],
  );
  const current = shown.find((item) => item.index === selected) ?? shown[0];

  // Bar counts come from the compiled sheet, so ask for one that matches the text.
  const { outOfDate, compileNow } = editor;
  useEffect(() => {
    if (outOfDate) void compileNow();
    // Once per text: a chart that fails to compile must not loop.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [source]);
  const rows = outOfDate ? null : (editor.compile?.rows ?? null);

  useEffect(() => {
    document.querySelector(".outline-row.is-selected")?.scrollIntoView?.({ block: "nearest" });
  }, [current?.index, source]);

  const jump = (line: number) => {
    onClose();
    // After the dialog has handed focus back.
    setTimeout(() => editor.jumpToLine(line));
  };
  /** Leaving after an edit puts the cursor on the section that was worked on. */
  const dismiss = () => (edited && current ? jump(current.section.line) : onClose());

  const apply = (next: string | null, index: number, done: string) => {
    if (next === null) return;
    if (editor.editorRef.current) editor.editorRef.current.replaceAll(next);
    else editor.setSource(next);
    setSelected(index);
    setQuery("");
    setEdited(true);
    setStatus(done);
    // A row button keeps the focus on the section it acted on, not on the place.
    const button = document.activeElement as HTMLElement | null;
    const row = button?.closest(".outline-row");
    if (!button || !row) return;
    const column = [...row.children].indexOf(button);
    setTimeout(() => {
      const moved = document.querySelectorAll(".outline-row")[index]?.children;
      const same = moved?.[column] as HTMLButtonElement | undefined;
      ((same?.disabled ? moved?.[0] : same) as HTMLElement | undefined)?.focus();
    });
  };
  const move = (index: number, step: -1 | 1) =>
    apply(
      moveSection(source, index, step),
      index + step,
      `Moved ${sections[index].title} ${step < 0 ? "up" : "down"}, now ${index + step + 1} of ${sections.length}`,
    );
  const duplicate = (index: number) =>
    apply(duplicateSection(source, index), index + 1, `Duplicated ${sections[index].title}`);

  const onKeyDown = (event: React.KeyboardEvent) => {
    const step = event.key === "ArrowUp" ? -1 : event.key === "ArrowDown" ? 1 : 0;
    if (!current) return;
    if (step && event.altKey) move(current.index, step);
    else if (step) {
      const next = shown[shown.indexOf(current) + step];
      if (next) {
        setSelected(next.index);
        setStatus(`${next.section.title}, ${next.index + 1} of ${sections.length}`);
      }
    } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "d") duplicate(current.index);
    else if (event.key === "Enter" && event.target instanceof HTMLInputElement) jump(current.section.line);
    else return;
    event.preventDefault();
  };

  return (
    <Modal title="Sections" onClose={dismiss} testId="outline" initialFocus=".outline-filter">
      <div onKeyDown={onKeyDown}>
        <input
          className="outline-filter"
          type="search"
          aria-label="Filter sections"
          placeholder="Filter sections"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        {shown.length === 0 && (
          <p className="muted">
            {sections.length ? "No matching sections" : "No sections yet. Start one with a line like “= Verse”."}
          </p>
        )}
        <ul className="outline-list">
          {shown.map(({ section, index }) => {
            const bars = rows && barCount(section, rows);
            return (
              <li key={index} className={`outline-row${index === current?.index ? " is-selected" : ""}`}>
                <button
                  type="button"
                  className="outline-jump"
                  aria-current={index === current?.index || undefined}
                  onClick={() => jump(section.line)}
                >
                  <span>{section.title}</span>
                  <span className="outline-bars">{bars === null ? "" : `${bars} ${bars === 1 ? "bar" : "bars"}`}</span>
                </button>
                <button
                  type="button"
                  className="icon-button outline-up"
                  aria-label={`Move ${section.title} up`}
                  title="Move up (Alt+Up)"
                  disabled={index === 0}
                  onClick={() => move(index, -1)}
                >
                  <ChevronDownIcon />
                </button>
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`Move ${section.title} down`}
                  title="Move down (Alt+Down)"
                  disabled={index === sections.length - 1}
                  onClick={() => move(index, 1)}
                >
                  <ChevronDownIcon />
                </button>
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`Duplicate ${section.title}`}
                  title="Duplicate (Ctrl+D)"
                  onClick={() => duplicate(index)}
                >
                  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" aria-hidden="true">
                    <path d="M5.5 5.5h8v8h-8zM10.5 5.5v-3h-8v8h3" />
                  </svg>
                </button>
              </li>
            );
          })}
        </ul>
        <p className="sr-only" role="status">{status}</p>
      </div>
    </Modal>
  );
}
