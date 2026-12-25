import { useState } from "react";
import { setPendingUpdate } from "../lib/update";
import { CloseIcon } from "./icons";

/** A toast that stays until answered. `onReload` resolves false if the page stays. */
export function UpdatePrompt({ onReload }: { onReload: () => Promise<boolean> }) {
  const [busy, setBusy] = useState(false);
  if (busy) {
    return (
      <div className="toast" role="status">
        <span className="spinner" aria-hidden="true" />
        <span>Updating…</span>
      </div>
    );
  }
  return (
    <div className="toast" role="status">
      <span>Update available</span>
      <button
        type="button"
        className="toast-action"
        onClick={() => {
          setBusy(true);
          void onReload().then((leaving) => setBusy(leaving));
        }}
      >
        Reload
      </button>
      <button
        type="button"
        className="toast-close"
        aria-label="Update later"
        onClick={() => setPendingUpdate(null)}
      >
        <CloseIcon />
      </button>
    </div>
  );
}
