import { Fragment, useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useBackClose } from "../lib/backClose";
import { isTouch } from "../lib/touch";
import { CloseIcon, MinusIcon, PlusIcon } from "./icons";

export type SettingsRow = {
  id: string;
  label: string;
  hint?: string;
  /** Heading above this row and the rows that share it. */
  group?: string;
  /** The value differs from its default; shows a marker and, with onReset, a reset. */
  changed?: boolean;
  onReset?: () => void;
  disabled?: boolean;
  control?: ReactNode;
  /** Full-width content under the row. */
  below?: ReactNode;
};

export type SettingsSection = {
  id: string;
  label: string;
  rows: SettingsRow[];
};

type Props = {
  open: boolean;
  title: string;
  subtitle?: ReactNode;
  sections: SettingsSection[];
  initialSection?: string | null;
  onClose: () => void;
  onResetSection?: (sectionId: string) => void;
  onResetAll?: () => void;
  footerNote?: ReactNode;
  /** Side panel over the source pane, so the preview stays in view. */
  docked?: boolean;
  testId: string;
};

export function Switch({ label, checked, onChange }: {
  label: string; checked: boolean; onChange: (checked: boolean) => void;
}) {
  return (
    <label className="switch">
      <input type="checkbox" aria-label={label} checked={checked} onChange={(event) => onChange(event.target.checked)} />
      <span className="switch-track" aria-hidden="true"><span /></span>
    </label>
  );
}

/** A short list of choices, one click each; arrow keys move within it. */
export function Segmented({ label, value, choices, onChange, onReselect }: {
  label: string; value: string; choices: Array<[value: string, text: string]>;
  onChange: (value: string) => void;
  /** A click on the choice already shown, which a radio does not report. */
  onReselect?: (value: string) => void;
}) {
  return (
    <span className="segmented" role="radiogroup" aria-label={label}>
      {choices.map(([choice, text]) => (
        <label key={choice}>
          <input type="radio" name={label} checked={value === choice} onChange={() => onChange(choice)} onClick={() => value === choice && onReselect?.(choice)} />
          <span>{text}</span>
        </label>
      ))}
    </span>
  );
}

/** On a phone, Enter means "done": leave the field so the keyboard goes away. */
export function doneOnEnter(event: KeyboardEvent<HTMLInputElement>) {
  if (event.key === "Enter" && isTouch()) event.currentTarget.blur();
}

/** Commits only in-range numbers while typing; clamps when focus leaves. */
export function NumberField({ label, value, min, max, onCommit, stepper = false }: {
  label: string; value: number; min: number; max: number;
  onCommit: (value: number) => void; stepper?: boolean;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const clamp = (next: number) => Math.max(min, Math.min(max, Math.round(next)));
  const step = (delta: number) => { setDraft(null); onCommit(clamp(value + delta)); };
  const input = (
    <input
      type="number"
      enterKeyHint="done"
      onKeyDown={doneOnEnter}
      aria-label={label}
      min={min}
      max={max}
      value={draft ?? String(value)}
      onChange={(event) => {
        const text = event.target.value;
        setDraft(text);
        if (text && Number(text) === clamp(Number(text))) onCommit(Number(text));
      }}
      onBlur={() => {
        if (draft) onCommit(clamp(Number(draft)));
        setDraft(null);
      }}
    />
  );
  if (!stepper) return input;
  return (
    <span className="stepper">
      <button type="button" aria-label={`Lower ${label}`} disabled={value <= min} onClick={() => step(-1)}><MinusIcon /></button>
      {input}
      <button type="button" aria-label={`Raise ${label}`} disabled={value >= max} onClick={() => step(1)}><PlusIcon /></button>
    </span>
  );
}

function matches(row: SettingsRow, needle: string): boolean {
  return `${row.label} ${row.hint ?? ""} ${row.group ?? ""}`.toLowerCase().includes(needle);
}

/** One shared shell for app settings and sheet options. */
export function SettingsWindow({
  open,
  title,
  subtitle,
  sections,
  initialSection,
  onClose,
  onResetSection,
  onResetAll,
  footerNote,
  docked = false,
  testId,
}: Props) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const [sectionId, setSectionId] = useState(initialSection ?? sections[0]?.id ?? "");
  const [query, setQuery] = useState("");

  useBackClose(open, onClose);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!open || !dialog) return;
    const returnFocus = document.activeElement as HTMLElement | null;
    setQuery("");
    if (!dialog.open) dialog.showModal();
    // The side panel is for quick edits, so start in its first field
    // (not on a phone, where that would raise the keyboard over the panel).
    const first = (docked && !isTouch() && dialog.querySelector<HTMLElement>(".settings-row input, .settings-row select"))
      || dialog.querySelector<HTMLElement>('[role="tab"][aria-selected="true"]');
    first?.focus();
    return () => returnFocus?.focus?.();
  }, [open, docked]);

  if (!open) return null;

  const needle = query.trim().toLowerCase();
  const current = sections.find((section) => section.id === sectionId) ?? sections[0];
  const filtered = needle
    ? sections
        .map((section) => ({
          ...section,
          rows: section.rows.filter((row) => matches(row, needle)),
        }))
        .filter((section) => section.rows.length > 0)
    : [];
  const changedCount = (section: SettingsSection) => section.rows.filter((row) => row.changed).length;

  const select = (id: string) => {
    setSectionId(id);
    setQuery("");
  };

  const renderRows = (section: SettingsSection) => (
    <div key={section.id} className="settings-rows" data-section={section.id}>
      {needle && <h3 className="settings-result-title">{section.label}</h3>}
      {section.rows.map((row, index) => (
        <Fragment key={row.id}>
          {row.group && row.group !== section.rows[index - 1]?.group && (
            <h4 className="settings-group-title">{row.group}</h4>
          )}
          <div
            className={`settings-row ${row.disabled ? "is-disabled" : ""} ${row.changed ? "is-changed" : ""}`}
            data-setting={row.id}
          >
            <div className="settings-row-label">
              <span title={row.changed ? "Changed from default" : undefined}>{row.label}</span>
              {row.hint && <small>{row.hint}</small>}
            </div>
            {row.control && <fieldset className="settings-row-control" disabled={row.disabled}>{row.control}</fieldset>}
            <div className="settings-row-reset">
              {row.changed && row.onReset && (
                <button type="button" onClick={row.onReset} aria-label={`Reset ${row.label}`}>
                  Reset
                </button>
              )}
            </div>
            {row.below && <div className="settings-row-below">{row.below}</div>}
          </div>
        </Fragment>
      ))}
    </div>
  );

  // Portalled so the styles of whatever opened it (top bar) cannot reach in.
  return createPortal(
    <dialog
      ref={dialogRef}
      className={`settings-window ${docked ? "is-docked" : ""}`}
      aria-labelledby={`${testId}-title`}
      data-testid={testId}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          onClose();
        }
      }}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="settings-shell">
        <header className="settings-header">
          <div className="settings-heading">
            <h2 id={`${testId}-title`}>{title}</h2>
            {subtitle && <p>{subtitle}</p>}
          </div>
          <button type="button" className="icon-button" aria-label="Close settings" onClick={onClose}>
            <CloseIcon />
          </button>
        </header>

        <div className="settings-main">
          <nav
            className="settings-nav"
            role="tablist"
            aria-label="Settings sections"
            aria-orientation={docked ? "horizontal" : "vertical"}
          >
            {sections.map((section) => {
              const active = !needle && current?.id === section.id;
              return (
                <button
                  key={section.id}
                  type="button"
                  role="tab"
                  id={`${testId}-tab-${section.id}`}
                  aria-selected={active}
                  aria-controls={`${testId}-panel-${section.id}`}
                  tabIndex={current?.id === section.id ? 0 : -1}
                  className={`settings-tab ${active ? "is-active" : ""}`}
                  onClick={() => select(section.id)}
                  onKeyDown={(event) => {
                    const delta = event.key === "ArrowDown" || event.key === "ArrowRight" ? 1
                      : event.key === "ArrowUp" || event.key === "ArrowLeft" ? -1 : 0;
                    if (!delta) return;
                    event.preventDefault();
                    const next = sections[(sections.indexOf(section) + delta + sections.length) % sections.length];
                    select(next.id);
                    document.getElementById(`${testId}-tab-${next.id}`)?.focus();
                  }}
                >
                  {section.label}
                </button>
              );
            })}
          </nav>

          <div className="settings-content">
            <label className="settings-search">
              <span className="sr-only">Search settings</span>
              <input
                type="search"
                enterKeyHint="search"
                onKeyDown={doneOnEnter}
                placeholder="Search settings…"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                aria-label="Search settings"
              />
            </label>
            <div
              className="settings-scroll"
              key={needle ? "search" : current?.id}
              id={current ? `${testId}-panel-${current.id}` : undefined}
              role={needle ? undefined : "tabpanel"}
              aria-labelledby={needle || !current ? undefined : `${testId}-tab-${current.id}`}
              tabIndex={-1}
            >
              {needle ? (
                filtered.length ? (
                  filtered.map(renderRows)
                ) : (
                  <p className="settings-empty">No settings match “{query.trim()}”.</p>
                )
              ) : (
                current && renderRows(current)
              )}
            </div>
          </div>
        </div>

        <footer className="settings-footer">
          <div className="settings-footer-note">{footerNote}</div>
          {onResetSection && current && (
            <button
              type="button"
              className="button"
              disabled={!changedCount(current)}
              onClick={() => onResetSection(current.id)}
            >
              Reset section
            </button>
          )}
          {onResetAll && (
            <button type="button" className="button" onClick={onResetAll}>
              Reset all
            </button>
          )}
          <button type="button" className="button" onClick={onClose}>
            Done
          </button>
        </footer>
      </div>
    </dialog>,
    document.body,
  );
}
