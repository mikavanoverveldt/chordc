import { useEditor } from "../app/store";
import { Modal } from "./Modal";

/** Shown when the active chart changed or vanished on disk under unsaved work. */
export function ConflictDialog() {
  const editor = useEditor();
  const tab = editor.activeTab;
  if (!tab?.conflict || tab.conflict.dismissed) return null;
  const deleted = tab.conflict.revision === null;
  const theirs = editor.inDrive ? "the version in Google Drive" : "the file on disk";
  // The first choice is the one that loses nothing; it takes focus.
  const choices = deleted
    ? [
        {
          label: "Save it again",
          detail: "Writes your version back to the same file.",
          run: () => void editor.saveDeletedAgain(),
        },
        {
          label: "Close without saving",
          detail: "Discards your version and closes the tab.",
          danger: true,
          run: () => editor.closeTab(tab.id, true),
        },
      ]
    : [
        {
          label: "Save mine as a copy",
          detail: "Keeps both: your version goes into a new file.",
          run: () => void editor.saveMineAsCopy(),
        },
        {
          label: "Use the other version",
          detail: `Replaces what you see here with ${theirs}.`,
          run: () => void editor.takeDiskVersion(),
        },
        {
          label: "Overwrite with mine",
          detail: `Replaces ${theirs} with what you see here.`,
          danger: true,
          run: () => void editor.overwriteDisk(),
        },
      ];
  return (
    <Modal
      // A file deleted while the dialog is open gets a fresh one, with focus.
      key={String(deleted)}
      title={
        deleted
          ? "This chart was deleted"
          : `This chart changed ${editor.inDrive ? "in Google Drive" : "on disk"}`
      }
      onClose={editor.dismissConflict}
      testId="conflict-dialog"
    >
      <p>
        <strong>{tab.name}</strong>{" "}
        {deleted ? "was deleted or moved" : "was changed"}{" "}
        {editor.inDrive ? "in Google Drive" : "outside this editor"}. Your version is
        still here, and nothing has been overwritten.
      </p>
      {editor.preferences.autosave === "file" && (
        <p className="muted">Autosave to this file is paused until you choose.</p>
      )}
      <div className="conflict-choices">
        {choices.map((choice, index) => (
          <button
            key={choice.label}
            type="button"
            className={`button ${index === 0 ? "primary" : choice.danger ? "danger" : ""}`}
            aria-label={choice.label}
            aria-describedby={`conflict-choice-${index}`}
            onClick={choice.run}
          >
            <strong>{choice.label}</strong>
            <span id={`conflict-choice-${index}`}>{choice.detail}</span>
          </button>
        ))}
      </div>
    </Modal>
  );
}
