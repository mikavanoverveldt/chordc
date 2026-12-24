/** Marking a chart in the folder as one New chart can start from. */
import { useCallback } from "react";
import { api } from "../api/client";
import { editFrontMatter } from "../lib/templates";
import { isDirty, type TabsState } from "./tabs";

export function useTemplateMark(
  inTurn: <T>(job: () => Promise<T>) => Promise<T>,
  { tabsRef, patchTab }: TabsState,
) {
  /** Only the `template:` line changes, on disk and in an open tab (as renaming a title does). */
  return useCallback(
    (path: string, on: boolean) =>
      inTurn(async () => {
        await api.settled();
        const file = await api.readFile(path);
        const mark = (source: string) =>
          editFrontMatter(source, { template: on ? "yes" : "" });
        const find = () => tabsRef.current.find((tab) => tab.path === path);
        // A conflicted tab is waiting for the user's choice; leave the file be.
        if (find()?.conflict) throw new Error("resolve its conflict first");
        const next = mark(file.source);
        const { revision } = await api.writeFile(path, next, file.revision);
        const tab = find();
        if (!tab) return;
        const current = tab.revision === file.revision;
        // A clean tab that is behind the disk just reloads at the next check.
        if (current || isDirty(tab)) {
          patchTab(tab.id, {
            source: mark(tab.source),
            ...(current && { savedSource: next, revision }),
          });
        }
      }),
    [inTurn, patchTab, tabsRef],
  );
}
