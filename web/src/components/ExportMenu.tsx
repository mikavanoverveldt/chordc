import type { RefObject } from "react";
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { useEditor } from "../app/store";
import { ChevronDownIcon, DownloadIcon } from "./icons";
import { exitGhost, menuKeys } from "./overlay";
import { useBackClose } from "../lib/backClose";
import { useTouch } from "../lib/touch";
import { copyAsText } from "../lib/textExport";
import { downloadExport, EXPORT_FORMATS, toastExported, type ExportFormat } from "../lib/export";

const EXTENSIONS: Record<ExportFormat, string> = {
  pdf: ".pdf",
  html: ".html",
  txt: ".txt",
  midi: ".mid",
  "midi-click": ".mid",
  chat: "",
  warnings: ".json",
};

/** The single export entry point in the top bar and home screen. */
export function ExportMenu({
  disabled,
  disabledTitle,
  onExport,
  buttonRef,
}: {
  disabled?: boolean;
  disabledTitle?: string;
  onExport?: (format: ExportFormat) => void;
  buttonRef?: RefObject<HTMLButtonElement | null>;
} = {}) {
  const editor = useEditor();
  const tab = editor.activeTab;
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement | null>(null);
  const managed = Boolean(onExport);
  const canExport = managed ? !disabled : Boolean(tab) && editor.compileStatus !== "error";
  const buttonDisabled = managed ? Boolean(disabled) : !tab;

  useEffect(() => {
    if (buttonDisabled) setOpen(false);
  }, [buttonDisabled]);

  const closeToTrigger = useCallback(() => {
    setOpen(false);
    ref.current?.querySelector<HTMLButtonElement>(".export-menu-button")?.focus();
  }, []);

  const touch = useTouch();
  useBackClose(open, closeToTrigger);

  useEffect(() => {
    if (!open) return;
    ref.current?.querySelector<HTMLElement>('[role="menuitem"]:not(:disabled)')?.focus();
    const onPointerDown = (event: PointerEvent) => {
      // The scrim is inside, and closes on click so the tap goes no further.
      if (!ref.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      closeToTrigger();
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open, closeToTrigger]);

  const download = async (format: ExportFormat) => {
    closeToTrigger();
    if (onExport) {
      onExport(format);
      return;
    }
    if (!tab) return;
    if (format === "chat") {
      const chart = { source: tab.source, name: tab.name, compileOptions: editor.compileOptions };
      void copyAsText([async () => chart], editor.toast);
      return;
    }
    try {
      const { filename } = await downloadExport({
        format,
        source: tab.source,
        name: tab.name,
        compileOptions: editor.compileOptions,
      });
      toastExported(editor.toast, `Exported ${filename}`);
    } catch (failure) {
      editor.toast("Export failed: " + (failure as Error).message, "error");
    }
  };

  return (
    <div
      className="export-menu"
      ref={ref}
      onKeyDown={(event) => {
        if (open && event.key === "Tab") closeToTrigger();
        else if (!open && event.key === "ArrowDown") {
          event.preventDefault();
          setOpen(true);
        } else menuKeys(event);
      }}
    >
      <button
        ref={buttonRef}
        type="button"
        className="button export-menu-button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Export"
        title={buttonDisabled && disabledTitle ? disabledTitle : "Export"}
        data-testid="export-menu"
        onClick={() => setOpen((value) => !value)}
        disabled={buttonDisabled}
      >
        <DownloadIcon />
        <span className="button-label">Export</span>
        <ChevronDownIcon size={12} className="button-caret" />
      </button>
      {open && touch && <div className="menu-scrim" aria-hidden="true" onClick={closeToTrigger} />}
      {open && (
        <div
          ref={exitGhost}
          className="more-menu-panel export-menu-panel"
          role="menu"
          aria-label="Export"
        >
          {EXPORT_FORMATS.map((item) => (
            <Fragment key={item.id}>
              {item.id === "warnings" && <div className="more-menu-divider" role="separator" />}
              <button
                type="button"
                role="menuitem"
                className="more-menu-item"
                disabled={!canExport}
                title={
                  !canExport
                    ? "Fix the compile error before exporting"
                    : item.id === "chat"
                      ? "Copy an aligned chart to paste into a chat or mail"
                      : `Download ${item.label}`
                }
                onClick={() => void download(item.id)}
              >
                {item.label}
                <span className="menu-hint" aria-hidden="true">{EXTENSIONS[item.id]}</span>
              </button>
            </Fragment>
          ))}
        </div>
      )}
    </div>
  );
}
