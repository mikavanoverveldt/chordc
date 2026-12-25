import { setPendingUpdate } from "../lib/update";
import { CloseIcon } from "./icons";

/** A toast that stays until answered. */
export function UpdatePrompt({ onReload }: { onReload: () => void }) {
  return (
    <div className="toast" role="status">
      <span>Update available</span>
      <button type="button" className="toast-action" onClick={onReload}>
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
