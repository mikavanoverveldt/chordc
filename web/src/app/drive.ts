/** Google Drive: status, browser sign-in, the file picker and copying. */
import { useCallback, useEffect, useRef, useState } from "react";
import { DRIVE_SIGNIN_EVENT, api } from "../api/client";
import type { DriveStatus, TreeResponse } from "../api/types";
import { SignInCancelled, browserHost, localPlace } from "../lib/host";
import { isDirty, type TabsState } from "./tabs";
import { errorMessage, type ShowToast } from "./toasts";

const POLL_MS = 1000;

/**
 * One sign-in (or pick) in the system browser: connect, then poll the status
 * until it is no longer waiting.  Leaving while it waits cancels it.
 */
export function useSignIn(onDone: (status: DriveStatus) => void) {
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** Bumped to make an older run's answers stale. */
  const runRef = useRef(0);
  const waitingRef = useRef(false);
  const timerRef = useRef(0);
  const doneRef = useRef(onDone);
  useEffect(() => {
    doneRef.current = onDone;
  });

  const finish = useCallback((message: string | null) => {
    runRef.current += 1;
    window.clearTimeout(timerRef.current);
    waitingRef.current = false;
    setWaiting(false);
    setError(message);
  }, []);

  const cancel = useCallback(() => {
    const pending = waitingRef.current;
    finish(null);
    if (!pending) return;
    browserHost?.cancel();
    void api.driveCancel().catch(() => undefined);
  }, [finish]);

  const start = useCallback(
    async (pick = false) => {
      finish(null);
      const run = runRef.current;
      waitingRef.current = true;
      setWaiting(true);
      const poll = () => {
        timerRef.current = window.setTimeout(async () => {
          try {
            const status = await api.driveStatus();
            if (run !== runRef.current) return;
            if (status.state === "waiting") return poll();
            if (status.state === "error") return finish(status.error || "Sign-in failed");
            finish(null);
            doneRef.current(status);
          } catch (failure) {
            if (run === runRef.current) finish(errorMessage(failure));
          }
        }, POLL_MS);
      };
      try {
        // Called before any await: the browser build opens a popup from the click.
        await (browserHost ? browserHost.connect(pick) : api.driveConnect(pick));
      } catch (failure) {
        if (run === runRef.current) {
          finish(failure instanceof SignInCancelled ? null : errorMessage(failure));
        }
        return;
      }
      if (run === runRef.current) poll();
      // Cancelled before the server had heard of it: tell it again.
      else if (!waitingRef.current) void api.driveCancel().catch(() => undefined);
    },
    [finish],
  );

  useEffect(() => cancel, [cancel]);

  return { waiting, error, start, cancel };
}

export function useDrive(
  ready: boolean,
  tree: TreeResponse | null,
  { tabsRef }: TabsState,
  {
    openFile,
    refreshTree,
  }: {
    openFile: (path: string) => Promise<boolean>;
    refreshTree: (silent?: boolean) => Promise<void>;
  },
  toast: ShowToast,
) {
  const inDrive = tree?.storage === "drive";
  const [driveStatus, setDriveStatus] = useState<DriveStatus | null>(null);
  const [driveStatusError, setDriveStatusError] = useState<string | null>(null);
  const [storageOpen, setStorageOpen] = useState(false);
  const [signInExpired, setSignInExpired] = useState(false);
  /** The reminder was closed: background polls must not keep reopening it. */
  const dismissedRef = useRef(false);
  const afterPickRef = useRef<((opened: boolean) => void) | undefined>(undefined);

  const refreshDriveStatus = useCallback(async () => {
    try {
      setDriveStatus(await api.driveStatus());
      setDriveStatusError(null);
    } catch (failure) {
      setDriveStatusError(errorMessage(failure));
    }
  }, []);

  useEffect(() => {
    if (!ready) return;
    void refreshDriveStatus();
    const onExpired = () => {
      setSignInExpired(true);
      if (!dismissedRef.current) setStorageOpen(true);
    };
    window.addEventListener(DRIVE_SIGNIN_EVENT, onExpired);
    return () => window.removeEventListener(DRIVE_SIGNIN_EVENT, onExpired);
  }, [ready, refreshDriveStatus]);

  const openStorage = useCallback(() => setStorageOpen(true), []);

  const closeStorage = useCallback(() => {
    dismissedRef.current = signInExpired;
    setStorageOpen(false);
  }, [signInExpired]);

  /** Take in the status that ended a successful sign-in or pick. */
  const signedIn = useCallback(
    (status: DriveStatus) => {
      setDriveStatus(status);
      setSignInExpired(false);
      dismissedRef.current = false;
      // Another account is another library, with its own tabs and drafts.
      if (inDrive && tree && tree.folder !== `Google Drive (${status.email})`) {
        window.location.reload();
      }
    },
    [inDrive, tree],
  );

  const pick = useSignIn((status) => {
    signedIn(status);
    void (async () => {
      await refreshTree(true);
      if (status.skipped.length) {
        toast(`Skipped, not a chart: ${status.skipped.join(", ")}`, "warn");
      }
      const opened = status.picked.length > 0 && (await openFile(status.picked[0]));
      afterPickRef.current?.(opened);
    })();
  });

  const { start } = pick;
  const openFromDrive = useCallback(
    (after?: (opened: boolean) => void) => {
      afterPickRef.current = after;
      void start(true);
    },
    [start],
  );

  /** Copy charts to the other library: Drive or this device (browser). */
  const copyToOther = useCallback(
    async (paths: string[]) => {
      const target = inDrive ? localPlace("this device") : "Google Drive";
      const unsaved = tabsRef.current.some(
        (tab) => tab.path && paths.includes(tab.path) && isDirty(tab),
      );
      try {
        await api.settled();
        const { copied, failures } = await api.driveCopy(paths);
        if (copied.length) {
          const count = `${copied.length} chart${copied.length === 1 ? "" : "s"}`;
          const note = unsaved ? " (unsaved edits are not included)" : "";
          toast(`Copied ${count} to ${target}${note}`, "success");
        }
        if (failures.length) toast(`Copy failed: ${failures.join("; ")}`, "error");
      } catch (failure) {
        toast(`Copy to ${target} failed: ${errorMessage(failure)}`, "error");
      }
    },
    [inDrive, tabsRef, toast],
  );

  return {
    inDrive,
    driveStatus,
    driveStatusError,
    refreshDriveStatus,
    storageOpen,
    openStorage,
    closeStorage,
    signInExpired,
    signedIn,
    pick,
    openFromDrive,
    copyToOther,
  };
}

export type DriveState = ReturnType<typeof useDrive>;
