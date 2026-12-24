/** Noticing changes made outside the editor, and resolving conflicts. */
import { useCallback, useEffect, useRef } from "react";
import { ApiError, api } from "../api/client";
import { reconcile, type DiskFile } from "../autosave/autosave";
import type { SavingState } from "./saving";
import type { TabsState } from "./tabs";
import type { ShowToast } from "./toasts";
import type { Tab } from "./types";

const POLL_MS = 10_000;

/** The file behind a tab: null if deleted, undefined if it cannot be read. */
export async function readDisk(path: string, known?: Tab): Promise<DiskFile | null | undefined> {
  try {
    const file = await api.pollFile(path, known?.revision);
    const source = file.unchanged ? known?.savedSource : file.source;
    return source === undefined ? undefined : { source, revision: file.revision };
  } catch (error) {
    return error instanceof ApiError && error.status === 404 ? null : undefined;
  }
}

export function useDisk(
  ready: boolean,
  { tabsRef, currentTab, patchTab }: TabsState,
  { saveAs, saveNow, inTurn }: SavingState,
  toast: ShowToast,
  inDrive: boolean,
) {
  const checkingRef = useRef(false);

  const checkDisk = useCallback(async () => {
    if (checkingRef.current) return;
    checkingRef.current = true;
    await inTurn(async () => {
      for (const { id } of tabsRef.current) {
        await api.settled();
        const tab = tabsRef.current.find((item) => item.id === id);
        if (!tab?.path) continue;
        const disk = await readDisk(tab.path, tab);
        // Any edit, save, rename or close meanwhile makes the answer stale.
        if (disk === undefined || !tabsRef.current.includes(tab)) continue;
        const patch = reconcile(tab, disk);
        if (!patch) continue;
        patchTab(id, patch);
        if (patch.source !== undefined && patch.source !== tab.source) {
          toast(`${tab.name} was updated from ${inDrive ? "Google Drive" : "disk"}`, "info");
        }
      }
    });
    checkingRef.current = false;
  }, [inDrive, inTurn, patchTab, tabsRef, toast]);

  useEffect(() => {
    if (!ready) return;
    const check = () => {
      if (document.visibilityState === "visible") void checkDisk();
    };
    const timer = window.setInterval(check, POLL_MS);
    window.addEventListener("focus", check);
    document.addEventListener("visibilitychange", check);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", check);
      document.removeEventListener("visibilitychange", check);
    };
  }, [ready, checkDisk]);

  const takeDiskVersion = useCallback(async () => {
    const tab = currentTab();
    if (!tab?.path) return;
    const path = tab.path;
    await inTurn(async () => {
      const disk = await readDisk(path);
      if (disk) {
        const saved = { savedSource: disk.source, conflict: undefined, recovered: false };
        patchTab(tab.id, { ...disk, ...saved });
      }
      else if (disk === null) patchTab(tab.id, { conflict: { revision: null } });
      else toast(`Could not read ${path}; your version is unchanged`, "error");
    });
  }, [currentTab, inTurn, patchTab, toast]);

  const overwriteDisk = useCallback(async () => {
    const tab = currentTab();
    const base = tab?.conflict?.revision;
    if (tab?.path && base) await saveNow(tab.id, { path: tab.path, base });
  }, [currentTab, saveNow]);

  const saveMineAsCopy = useCallback(async () => {
    const tab = currentTab();
    if (!tab) return;
    const suggested = tab.name.replace(/(\.[^./]*)?$/, " (mine)$1");
    const name = window.prompt("Save your version as:", suggested);
    if (name) await saveAs(name);
  }, [currentTab, saveAs]);

  const saveDeletedAgain = useCallback(async () => {
    const path = currentTab()?.path;
    if (!path) return;
    // Its folder may be gone too; creating one that exists just fails.
    const parts = path.split("/").slice(0, -1);
    for (let depth = 1; depth <= parts.length; depth += 1) {
      await api.create(parts.slice(0, depth).join("/"), "", true).catch(() => undefined);
    }
    await saveAs(path);
  }, [currentTab, saveAs]);

  const dismissConflict = useCallback(() => {
    const tab = currentTab();
    if (tab?.conflict) patchTab(tab.id, { conflict: { ...tab.conflict, dismissed: true } });
  }, [currentTab, patchTab]);

  return { takeDiskVersion, overwriteDisk, saveMineAsCopy, saveDeletedAgain, dismissConflict };
}
