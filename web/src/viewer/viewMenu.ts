/**
 * The entries of the viewer's View menu, in menu order. A feature is one entry here plus its
 * own file (see `ViewItem` in viewOptions.ts). Put yours under the closest heading.
 */
import { Autoscroll, AUTOSCROLL_EVENT } from "./Autoscroll";
import type { ViewItem } from "./viewOptions";

export const viewItems: ViewItem[] = [
  // How the sheet looks

  // What is on the sheet

  // Playing along
  {
    id: "autoscroll",
    type: "action",
    label: "Autoscroll",
    shortcut: "a",
    Part: Autoscroll,
    run: () => window.dispatchEvent(new Event(AUTOSCROLL_EVENT)),
  },

  // Moving through the set
];
