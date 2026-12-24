import { useEditor } from "../app/store";
import { Modal } from "./Modal";
import type { LibraryFile } from "../lib/libraryOps";

export function LibraryDeleteDialog({
  files,
  unsaved,
  onClose,
  onConfirm,
  testId = "library-delete-dialog",
  confirmTestId = "library-delete-confirm",
}: {
  files: LibraryFile[];
  /** Names that have unsaved changes in an open tab. */
  unsaved?: Set<string>;
  onClose: () => void;
  onConfirm: () => void | Promise<void>;
  testId?: string;
  confirmTestId?: string;
}) {
  const { inDrive } = useEditor();
  const count = files.length;
  const unsavedFiles = files.filter((file) => unsaved?.has(file.path));
  return (
    <Modal
      title={`Delete ${count} chart${count === 1 ? "" : "s"}?`}
      onClose={onClose}
      testId={testId}
      initialFocus='[data-autofocus="cancel"]'
    >
      <p>
        {inDrive
          ? `This moves the file${count === 1 ? "" : "s"} to Google Drive's trash.`
          : `This removes the saved file${count === 1 ? "" : "s"} from the library.`}
        You can undo this for a few seconds.
      </p>
      <ul className="home-delete-list">
        {files.slice(0, 5).map((file) => (
          <li key={file.path} className="file-name" title={file.path}>{file.name}</li>
        ))}
        {count > 5 && <li>and {count - 5} more</li>}
      </ul>
      {unsavedFiles.length > 0 && (
        <p className="text-warning">
          Unsaved changes in {unsavedFiles.map((file) => file.name).join(", ")} will be lost.
        </p>
      )}
      <div className="modal-actions">
        <button
          type="button"
          className="button"
          data-autofocus="cancel"
          onClick={onClose}
        >
          Cancel
        </button>
        <button
          type="button"
          className="button danger"
          data-testid={confirmTestId}
          onClick={() => void onConfirm()}
        >
          Delete {count} chart{count === 1 ? "" : "s"}
        </button>
      </div>
    </Modal>
  );
}
