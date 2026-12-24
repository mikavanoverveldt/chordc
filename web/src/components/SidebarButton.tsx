import type { MouseEvent } from "react";
import { SidebarIcon } from "./icons";

/** The side panel's show/hide button, the same in the editor and the song viewer. */
export function SidebarButton({
  open,
  what,
  onClick,
}: {
  open: boolean;
  what: string;
  onClick: (event: MouseEvent<HTMLButtonElement>) => void;
}) {
  return (
    <button
      type="button"
      className="icon-button sidebar-toggle"
      aria-label={`${open ? "Hide" : "Show"} ${what}`}
      aria-pressed={open}
      onClick={onClick}
      title="Toggle sidebar (Ctrl+B)"
    >
      <SidebarIcon />
    </button>
  );
}
