/**
 * The entries of the viewer's View menu, in menu order. A feature is one entry here plus its
 * own file (see `ViewItem` in viewOptions.ts). Put yours under the closest heading.
 */
import { STAGE_DARK, StageDark } from "./stageDark";
import { twoPageItem } from "./twoPageSpread";
import { HalfPageTurns } from "./HalfPageTurns";
import type { ViewItem } from "./viewOptions";

export const viewItems: ViewItem[] = [
  // How the sheet looks
  { id: STAGE_DARK, type: "toggle", label: "Dark stage mode", shortcut: "n", Part: StageDark },
  twoPageItem,

  // What is on the sheet

  // Playing along
  { id: "halfturns", type: "toggle", label: "Half-page turns", Part: HalfPageTurns },

  // Moving through the set
];
