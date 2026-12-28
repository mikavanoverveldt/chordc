/** Everything about choosing and signing in to the library's storage. */
import { useEffect, useId, useState, type ReactNode } from "react";
import { api } from "../api/client";
import { useSignIn } from "../app/drive";
import { useEditor } from "../app/store";
import { errorMessage } from "../app/toasts";
import { useDesktop } from "../lib/desktop";
import { browserHost, localPlace, type BrowserHost } from "../lib/host";
import { LibraryBackup } from "./LibraryBackup";
import { Modal } from "./Modal";

/** "Finish in your browser", with a way out. */
function Waiting({ text, onCancel }: { text: string; onCancel: () => void }) {
  return (
    <div className="storage-actions">
      <span role="status">{text}</span>
      <button type="button" className="button" onClick={onCancel}>Cancel</button>
    </div>
  );
}

function KeepSignedIn({ host }: { host: BrowserHost }) {
  const [keep, setKeep] = useState(() => host.keepSignedIn());
  const hint = useId();
  return (
    <div className="storage-option">
      <label>
        <input
          type="checkbox"
          checked={keep}
          aria-describedby={hint}
          onChange={(event) => {
            const next = event.target.checked;
            host.setKeepSignedIn(next);
            setKeep(next);
          }}
        />
        <span>Keep me signed in</span>
      </label>
      <p id={hint} className="muted">
        Stay signed in on this device after closing the browser. Google still requires you to
        sign in again after about an hour.
      </p>
    </div>
  );
}

function Choice({ title, current, children }: {
  title: string;
  current: boolean;
  children: ReactNode;
}) {
  return (
    <section className="storage-choice" aria-label={title} aria-current={current || undefined}>
      <h3>
        {title}
        {current && <span className="storage-current">Current</span>}
      </h3>
      {children}
    </section>
  );
}

function StorageChoices() {
  const editor = useEditor();
  const desktop = useDesktop();
  const toDrive = desktop?.use_drive ?? browserHost?.use_drive;
  const toLocal = desktop?.use_local ?? browserHost?.use_local;
  const { driveStatus: status, inDrive, signInExpired: expired, refreshDriveStatus } = editor;

  const run = (action?: () => Promise<void>) => {
    void action?.().catch((error: unknown) => editor.toast(errorMessage(error), "error"));
  };

  const flow = useSignIn((next) => {
    editor.signedIn(next);
    if (inDrive) {
      editor.toast("Signed in to Google Drive", "success");
      void editor.refreshTree(true);
    } else if (!expired) {
      // A renewed sign-in (say, after a failed copy) must not switch libraries.
      run(toDrive);
    }
  });

  useEffect(() => {
    void refreshDriveStatus();
  }, [refreshDriveStatus]);

  const signOut = async () => {
    try {
      await api.driveDisconnect();
      browserHost?.forget();
    } catch (error) {
      editor.toast("Sign out failed: " + errorMessage(error), "error");
    }
    await refreshDriveStatus();
  };

  const signIn = (
    <>
      {expired && <p className="form-error" role="alert">Sign in to Google Drive again.</p>}
      {flow.error && <p className="form-error" role="alert">{flow.error}</p>}
      {flow.waiting ? (
        <Waiting
          text={browserHost ? "Finish signing in in the Google window" : "Finish signing in in your browser"}
          onCancel={flow.cancel}
        />
      ) : (
        <div className="storage-actions">
          <button type="button" className="button primary" onClick={() => void flow.start()}>
            Sign in with Google
          </button>
        </div>
      )}
    </>
  );

  const drive = !status ? (
    <>
      <p className="muted">{editor.driveStatusError ?? "Checking Google Drive…"}</p>
      {editor.driveStatusError && (
        <div className="storage-actions">
          <button type="button" className="button" onClick={() => void refreshDriveStatus()}>
            Check again
          </button>
        </div>
      )}
    </>
  ) : !status.configured && browserHost ? (
    <p>Google Drive is not set up on this site.</p>
  ) : !status.configured ? (
    <>
      <p>Google Drive is not available in this copy of chordc yet.</p>
      <div className="storage-actions">
        <button type="button" className="button" onClick={() => void refreshDriveStatus()}>
          Check again
        </button>
      </div>
    </>
  ) : !status.connected || expired ? (
    signIn
  ) : (
    <>
      <p className="muted">{status.email}</p>
      <div className="storage-actions">
        {!inDrive && toDrive && (
          <button type="button" className="button primary" onClick={() => run(toDrive)}>
            Use Google Drive
          </button>
        )}
        <button type="button" className="button" disabled={inDrive} onClick={() => void signOut()}>
          Sign out
        </button>
        {inDrive && <span className="muted">Switch to {localPlace("this device")} to sign out.</span>}
      </div>
    </>
  );

  // The Drive library's own name says nothing about the folder on this device.
  const folder = inDrive ? null : editor.tree?.folder;

  return (
    <>
      <Choice title="Google Drive" current={inDrive}>
        {drive}
        {browserHost && status?.configured && <KeepSignedIn host={browserHost} />}
      </Choice>
      <Choice title={browserHost ? "This browser" : "This device"} current={!inDrive}>
        {browserHost ? (
          <p className="muted">
            Charts are kept inside this browser. Clearing site data deletes them, so back up
            now and then, or use Google Drive.
          </p>
        ) : (
          <p className="muted" title={folder ?? undefined}>
            {folder?.split(/[\\/]/).filter(Boolean).pop() ?? "A folder on this computer."}
          </p>
        )}
        <div className="storage-actions">
          {inDrive && toLocal && (
            <button type="button" className="button" onClick={() => run(toLocal)}>
              {browserHost ? "Use this browser" : "Use this folder"}
            </button>
          )}
          {desktop?.pick_folder && (
            <button type="button" className="button" onClick={() => run(desktop.pick_folder)}>
              Choose another folder…
            </button>
          )}
        </div>
        {browserHost && !inDrive && <LibraryBackup />}
      </Choice>
      {!desktop && !browserHost && (
        <p className="muted">
          To switch here, restart with <code>chordc serve --drive</code> for Google Drive, or
          without <code>--drive</code> for a folder.
        </p>
      )}
    </>
  );
}

/** The storage dialog, and the wait while Google's file picker is open. */
export function DriveDialogs() {
  const editor = useEditor();
  const { pick } = editor;
  return (
    <>
      {editor.storageOpen && (
        <Modal title="Where are your charts?" onClose={editor.closeStorage} testId="storage-dialog">
          <StorageChoices />
        </Modal>
      )}
      {(pick.waiting || pick.error) && (
        <Modal title="Open from Google Drive" onClose={pick.cancel} testId="drive-pick-dialog">
          {pick.waiting ? (
            <Waiting
              text={browserHost ? "Choose your charts in the Google window" : "Choose your charts in the browser"}
              onCancel={pick.cancel}
            />
          ) : (
            <>
              <p className="form-error" role="alert">{pick.error}</p>
              <div className="modal-actions">
                <button type="button" className="button" onClick={pick.cancel}>Close</button>
                <button type="button" className="button primary" onClick={() => void pick.start(true)}>
                  Try again
                </button>
              </div>
            </>
          )}
        </Modal>
      )}
    </>
  );
}

/** What the start-up error screen offers when Google Drive is the problem. */
export function DriveFatalActions({ status, onRetry }: { status: number; onRetry: () => void }) {
  const desktop = useDesktop();
  const flow = useSignIn(onRetry);
  const toLocal = desktop?.use_local ?? browserHost?.use_local;
  if (![401, 502, 503].includes(status)) return null;
  return (
    <>
      {flow.error && <p className="form-error" role="alert">{flow.error}</p>}
      {flow.waiting && (
        <Waiting text="Finish signing in in your browser" onCancel={flow.cancel} />
      )}
      <div className="storage-actions">
        {status === 401 && !flow.waiting && (
          <button type="button" className="button primary" onClick={() => void flow.start()}>
            Sign in with Google
          </button>
        )}
        {toLocal && (
          <button type="button" className="button" onClick={() => void toLocal()}>
            {browserHost ? "Use this browser" : "Use this device"}
          </button>
        )}
      </div>
    </>
  );
}
