/**
 * The entries of the viewer's View menu, in menu order. A feature is one entry here plus its
 * own file (see `ViewItem` in viewOptions.ts). Put yours under the closest heading.
 */
import { enterStageLock, StageLock } from "./StageLock";
import type { ViewItem } from "./viewOptions";

export const viewItems: ViewItem[] = [
  // How the sheet looks

  // What is on the sheet

  // Playing along
  { id: "stage-lock", type: "action", label: "Full screen", shortcut: "f", run: enterStageLock, Part: StageLock },

  // Moving through the set
];
