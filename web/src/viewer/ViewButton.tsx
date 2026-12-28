/** The viewer's View button and its menu, dressed as the Export menu. */
import { useCallback, useEffect, useRef, useState, type MouseEvent } from "react";
import { CheckIcon, ChevronDownIcon, ViewIcon } from "../components/icons";
import { exitGhost, menuKeys } from "../components/overlay";
import { useBackClose } from "../lib/backClose";
import { useTouch } from "../lib/touch";
import { useViewOption, type ViewContext, type ViewItem } from "./viewOptions";

type Pick = (event: MouseEvent, change: () => void) => void;

function Entry({
  label,
  role = "menuitem",
  checked,
  shortcut,
  onClick,
}: {
  label: string;
  role?: "menuitem" | "menuitemcheckbox" | "menuitemradio";
  checked?: boolean;
  shortcut?: string;
  onClick: (event: MouseEvent) => void;
}) {
  return (
    <button
      type="button"
      role={role}
      aria-checked={checked}
      aria-keyshortcuts={shortcut}
      className="more-menu-item"
      onClick={onClick}
    >
      {label}
      <span className="view-menu-end">
        {shortcut && <span className="menu-hint" aria-hidden="true">{shortcut.toUpperCase()}</span>}
        <span className="view-menu-check">{checked && <CheckIcon />}</span>
      </span>
    </button>
  );
}

function Toggle({ item, pick }: { item: ViewItem; pick: Pick }) {
  const [on, set] = useViewOption(item.id, false);
  return (
    <Entry
      role="menuitemcheckbox"
      label={item.label}
      shortcut={item.shortcut}
      checked={on}
      onClick={(event) => pick(event, () => set(!on))}
    />
  );
}

type ChoiceProps = { item: ViewItem & { type: "choice" }; view: ViewContext; pick: Pick };

function Choice({ item, view, pick }: ChoiceProps) {
  const [value, set] = useViewOption(item.id, item.choices[0].value);
  return (
    <div className="view-menu-choice" role="group" aria-label={item.label}>
      <div className="view-menu-heading" aria-hidden="true">
        {item.label}
        {item.shortcut && <span className="menu-hint">{item.shortcut.toUpperCase()}</span>}
      </div>
      {item.choices.map((choice) => (
        <Entry
          key={choice.value}
          role="menuitemradio"
          label={typeof choice.label === "function" ? choice.label(view) : choice.label}
          checked={value === choice.value}
          onClick={(event) => pick(event, () => set(choice.value))}
        />
      ))}
    </div>
  );
}

/** Nothing at all while there are no items. */
export function ViewButton({ items, view }: { items: ViewItem[]; view: ViewContext }) {
  const [wanted, setOpen] = useState(false);
  const open = wanted && items.length > 0;
  const ref = useRef<HTMLDivElement>(null);
  const touch = useTouch();

  const closeToTrigger = useCallback(() => {
    setOpen(false);
    ref.current?.querySelector<HTMLButtonElement>(".view-menu-button")?.focus();
  }, []);
  useBackClose(open, closeToTrigger);

  useEffect(() => {
    if (!open) return;
    ref.current?.querySelector<HTMLElement>(".more-menu-item")?.focus();
    const onPointerDown = (event: PointerEvent) => {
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

  if (!items.length) return null;

  // A keyboard pick goes back to the button; a click leaves the keys on the sheet.
  const pick: Pick = (event, change) => {
    if (event.detail === 0) closeToTrigger();
    else setOpen(false);
    change();
  };

  return (
    <div
      className="export-menu view-menu"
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
        type="button"
        className="button export-menu-button view-menu-button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="View"
        title="View"
        onClick={() => setOpen(!open)}
      >
        <ViewIcon />
        <span className="button-label">View</span>
        <ChevronDownIcon size={12} className="button-caret" />
      </button>
      {open && touch && <div className="menu-scrim" aria-hidden="true" onClick={closeToTrigger} />}
      {open && (
        <div ref={exitGhost} className="more-menu-panel export-menu-panel view-menu-panel" role="menu" aria-label="View">
          {items.map((item) =>
            item.type === "toggle" ? (
              <Toggle key={item.id} item={item} pick={pick} />
            ) : item.type === "choice" ? (
              <Choice key={item.id} item={item} view={view} pick={pick} />
            ) : (
              <Entry
                key={item.id}
                label={item.label}
                shortcut={item.shortcut}
                onClick={(event) => pick(event, () => item.run(view))}
              />
            ),
          )}
        </div>
      )}
    </div>
  );
}
