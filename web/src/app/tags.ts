/** Add or remove tags on a chart file, keeping an open tab in step. */
import { useCallback } from "react";
import { api } from "../api/client";
import { chartTags, editTags, hasTag } from "../lib/tags";
import type { SavingState } from "./saving";
import { isDirty, type TabsState } from "./tabs";

export function useRetag(
  inTurn: SavingState["inTurn"],
  { tabsRef, patchTab }: TabsState,
) {
  /** Resolves to what really changed, so it can be undone. */
  return useCallback(
    (path: string, add: string[], remove: string[]) =>
      inTurn(async () => {
        await api.settled();
        const file = await api.readFile(path);
        const next = editTags(file.source, add, remove);
        const before = chartTags(file.source);
        const after = chartTags(next);
        const change = {
          added: after.filter((tag) => !hasTag(before, tag)),
          removed: before.filter((tag) => !hasTag(after, tag)),
        };
        // No PDF is asked for: tags are never printed.
        const written =
          next === file.source ? file : await api.writeFile(path, next, file.revision);
        const tab = tabsRef.current.find((item) => item.path === path);
        if (tab) {
          const current = tab.revision === file.revision && !tab.conflict;
          // A clean tab that is behind the disk just reloads at the next check.
          if (current || isDirty(tab)) {
            patchTab(tab.id, {
              source: editTags(tab.source, add, remove),
              ...(current && { savedSource: next, revision: written.revision }),
            });
          }
        }
        return change;
      }),
    [inTurn, patchTab, tabsRef],
  );
}
