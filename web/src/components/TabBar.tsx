import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useEditor } from "../app/store";
import { ChevronDownIcon, CloseIcon, FileName, PlusIcon } from "./icons";

const baseName = (name: string) => name.slice(name.lastIndexOf("/") + 1);

/** Every open chart in one list, offered once the tabs no longer fit. */
function TabList() {
  const editor = useEditor();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    ref.current?.querySelector<HTMLElement>('[aria-current="true"]')?.focus();
    const onPointerDown = (event: PointerEvent) => {
      if (!ref.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (!open) return;
    if (event.key === "Escape") {
      setOpen(false);
      ref.current?.querySelector<HTMLElement>("button")?.focus();
    }
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    const items = [...ref.current!.querySelectorAll<HTMLElement>('[role="menuitem"]')];
    const at = items.indexOf(document.activeElement as HTMLElement);
    items[(at + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length]?.focus();
  };

  return (
    <div className="tab-overflow" ref={ref} onKeyDown={onKeyDown}>
      <button
        type="button"
        className="tab-tool"
        aria-label="List open charts"
        aria-haspopup="menu"
        aria-expanded={open}
        title={`${editor.tabs.length} open charts`}
        onClick={() => setOpen((value) => !value)}
      >
        <ChevronDownIcon size={14} />
      </button>
      {open && (
        <div className="more-menu-panel tab-overflow-panel" role="menu" aria-label="Open chart list">
          {editor.tabs.map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="menuitem"
              className="more-menu-item"
              aria-current={tab.id === editor.activeId}
              title={tab.path || tab.name}
              onClick={() => {
                setOpen(false);
                editor.activateTab(tab.id);
              }}
            >
              <FileName name={tab.name} />
              {editor.isDirty(tab) && <span className="tab-unsaved" role="img" aria-label="Unsaved" />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export function TabBar() {
  const editor = useEditor();
  const listRef = useRef<HTMLDivElement | null>(null);
  const [overflow, setOverflow] = useState(false);

  useLayoutEffect(() => {
    const list = listRef.current;
    if (!list) return;
    const measure = () => setOverflow(list.scrollWidth > list.clientWidth + 1);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(list);
    return () => observer.disconnect();
  }, [editor.tabs.length]);

  useEffect(() => {
    listRef.current
      ?.querySelector<HTMLElement>(".tab.is-active")
      ?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [editor.activeId, editor.tabs.length, overflow]);

  const onKeyDown = (event: React.KeyboardEvent, index: number) => {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    event.preventDefault();
    const delta = event.key === "ArrowRight" ? 1 : -1;
    const next = editor.tabs[(index + delta + editor.tabs.length) % editor.tabs.length];
    editor.activateTab(next.id);
    listRef.current?.querySelector<HTMLElement>(`[data-id="${next.id}"] [role="tab"]`)?.focus();
  };

  const names = editor.tabs.map((tab) => baseName(tab.name));
  return (
    <div className="topbar-tabs" role="tablist" aria-label="Open charts">
      <div
        ref={listRef}
        className="tab-scroll"
        role="presentation"
        onWheel={(event) => {
          if (!event.deltaX) event.currentTarget.scrollLeft += event.deltaY;
        }}
      >
        {editor.tabs.map((tab, index) => {
          const active = tab.id === editor.activeId;
          const dirty = editor.isDirty(tab);
          const base = baseName(tab.name);
          const folder = tab.name.slice(0, tab.name.length - base.length);
          // The folder shows only when two open charts share a file name.
          const ambiguous = names.indexOf(base) !== names.lastIndexOf(base);
          return (
            <div
              key={tab.id}
              data-id={tab.id}
              className={`tab ${active ? "is-active" : ""} ${dirty ? "is-dirty" : ""}`}
              // Middle click closes; preventing mousedown stops the autoscroll cursor.
              onMouseDown={(event) => {
                if (event.button === 1) event.preventDefault();
              }}
              onAuxClick={(event) => {
                if (event.button === 1) editor.closeTab(tab.id);
              }}
            >
              <button
                type="button"
                role="tab"
                aria-selected={active}
                tabIndex={active ? 0 : -1}
                className="tab-label"
                data-testid={active ? "active-file" : `tab-${tab.name}`}
                onClick={() => editor.activateTab(tab.id)}
                onKeyDown={(event) => onKeyDown(event, index)}
                title={tab.path || tab.name}
              >
                {folder && !ambiguous && <span className="sr-only">{folder}</span>}
                <FileName name={base} />
                {folder && ambiguous && <span className="tab-folder">{folder.slice(0, -1)}</span>}
                {dirty && <span className="tab-unsaved" role="img" aria-label="Unsaved">●</span>}
              </button>
              <button
                type="button"
                className="tab-close"
                aria-label={`Close ${tab.name}`}
                title="Close (middle-click)"
                onClick={() => editor.closeTab(tab.id)}
              >
                <CloseIcon />
              </button>
            </div>
          );
        })}
      </div>
      <button type="button" className="tab-tool tab-new" aria-label="New chart" title="New chart (Ctrl+N)" onClick={() => editor.setNewChartOpen(true)}>
        <PlusIcon />
      </button>
      {overflow && <TabList />}
    </div>
  );
}
