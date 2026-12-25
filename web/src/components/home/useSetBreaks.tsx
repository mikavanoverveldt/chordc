/** The library's divider rows, and adding, renaming, moving and removing them. */
import { useState } from "react";
import { api } from "../../api/client";
import type { Compilation, SetBreak } from "../../api/types";
import { errorMessage, type ShowToast } from "../../app/toasts";
import { breakToken, nextBreakName, stepBreak } from "../../lib/setBreaks";
import { ContextMenu } from "../ContextMenu";
import type { DividerDrop } from "./setOrder";

export function useSetBreaks({
  book,
  reload,
  toast,
  say,
}: {
  /** The compilation being listed, if its dividers are to be shown. */
  book: Compilation | undefined;
  reload: () => Promise<void>;
  toast: ShowToast;
  /** For screen readers. */
  say: (message: string) => void;
}) {
  const [menu, setMenu] = useState<{ x: number; y: number; index: number } | null>(null);
  const breaks = book?.breaks ?? [];

  const save = async (target: Compilation, next: SetBreak[]) => {
    try {
      await api.updateCompilation({ id: target.id, breaks: next });
      await reload();
      return true;
    } catch (failure) {
      toast(`Could not change ${target.name}: ${errorMessage(failure)}`, "error");
      return false;
    }
  };

  const add = async (target: Compilation, before: string | null) => {
    const current = target.breaks ?? [];
    const name = window
      .prompt("Name of the break (Set 2, Break, Encore…):", nextBreakName(current))
      ?.trim();
    if (!name) return;
    if (await save(target, [...current, { name, before }])) say(`Added ${name}`);
  };

  const rename = async (index: number) => {
    const name = window.prompt("Rename break to:", breaks[index].name)?.trim();
    if (!book || !name || name === breaks[index].name) return;
    await save(book, breaks.map((item, i) => (i === index ? { ...item, name } : item)));
  };

  const remove = async (index: number) => {
    if (!book) return;
    const { name } = breaks[index];
    if (!(await save(book, breaks.filter((_, i) => i !== index)))) return;
    toast(`Removed ${name} from ${book.name}`, "success", {
      label: "Undo",
      run: () => void save(book, breaks),
    });
  };

  const move = async (index: number, step: -1 | 1) => {
    if (!book) return;
    const { name } = breaks[index];
    if (await save(book, stepBreak(breaks, index, step, book.charts))) {
      say(`Moved ${name} ${step < 0 ? "up" : "down"}`);
    }
  };

  /** The dividers that go before the song `before`; null: after the last one.
   * `drop` makes one a place to drop songs beside. */
  const rows = (before: string | null, drop: (id: string) => DividerDrop) =>
    breaks.flatMap((item, index) => {
      if (item.before !== before) return [];
      const { dropClass = "", ...dropProps } = drop(breakToken(index));
      return (
        <div
          key={`break-${index}`}
          role="row"
          className={`home-break ${dropClass}`}
          {...dropProps}
          onContextMenu={(event) => {
            event.preventDefault();
            setMenu({ x: event.clientX, y: event.clientY, index });
          }}
        >
          <span role="cell" className="home-break-name">{item.name}</span>
          <span role="cell">
            <button
              type="button"
              className="home-break-more"
              aria-label={`Actions for break ${item.name}`}
              aria-haspopup="menu"
              onClick={(event) => {
                const rect = event.currentTarget.getBoundingClientRect();
                setMenu({ x: rect.right, y: rect.bottom, index });
              }}
            >
              ⋯
            </button>
          </span>
        </div>
      );
    });

  const open = menu && breaks[menu.index];
  return {
    add,
    rows,
    menu: menu && open && book && (
      <ContextMenu
        x={menu.x}
        y={menu.y}
        label={`Actions for break ${open.name}`}
        items={[
          { id: "rename", label: "Rename", run: () => void rename(menu.index) },
          ...([-1, 1] as const).map((step) => ({
            id: step < 0 ? "break-up" : "break-down",   // Alt+arrows move songs, not breaks
            label: step < 0 ? "Move up" : "Move down",
            disabled: stepBreak(breaks, menu.index, step, book.charts) === breaks,
            run: () => void move(menu.index, step),
          })),
          { id: "remove", label: "Remove break", run: () => void remove(menu.index) },
        ]}
        onClose={() => setMenu(null)}
      />
    ),
  };
}
