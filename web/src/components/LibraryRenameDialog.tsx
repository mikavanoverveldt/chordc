import { useState } from "react";
import { useEditor } from "../app/store";
import { api } from "../api/client";
import { parseFrontMatter } from "../lib/frontmatter";
import { useTouch } from "../lib/touch";
import { renameLibraryFile, type LibraryFile } from "../lib/libraryOps";
import { Modal } from "./Modal";

export function LibraryRenameDialog({
  file,
  onClose,
  onRenamed,
  testId = "library-rename-dialog",
  byTitle = false,
}: {
  file: LibraryFile;
  onClose: () => void;
  onRenamed: (path: string) => void;
  testId?: string;
  /** The list shows titles: rename the chart's `title:` too, if it has one. */
  byTitle?: boolean;
}) {
  const editor = useEditor();
  const [value, setValue] = useState((byTitle && file.title) || file.name);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const touch = useTouch();

  const submit = async () => {
    setBusy(true);
    try {
      const title = value.trim();
      // Unchanged: nothing to do, however the file happens to be named.
      if (byTitle && title === file.title) return onClose();
      if (!title) throw new Error("Enter a name.");
      if (byTitle && parseFrontMatter((await api.readFile(file.path)).source).fields.title) {
        const { path, tabOnly } = await editor.retitle(file.path, title);
        onRenamed(path);
        if (tabOnly) {
          editor.toast("Renamed in the open tab; save it to update the title in the list", "warn");
        } else editor.toast(`Renamed to ${title}`, "success");
      } else {
        const path = await renameLibraryFile(file, value);
        editor.followPaths([{ from: file.path, to: path }]);
        onRenamed(path);
        editor.toast(`Renamed to ${path}`, "success");
      }
      onClose();
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title="Rename chart"
      onClose={onClose}
      testId={testId}
      initialFocus='[data-autofocus="rename"]'
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <label className="form-field">
          <span>{byTitle ? "Name" : "File name"}</span>
          <input
            data-autofocus="rename"
            value={value}
            onFocus={(event) => event.target.select()}
            aria-label="New chart name"
            {...(touch && {
              enterKeyHint: "done" as const,
              ...(byTitle ? { autoCapitalize: "words" } : { autoCapitalize: "off", autoCorrect: "off", spellCheck: false }),
            })}
            onChange={(event) => {
              setValue(event.target.value);
              setError(null);
            }}
          />
        </label>
        {error && <p className="text-error" role="alert">{error}</p>}
        <div className="modal-actions">
          <button type="button" className="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="button primary" disabled={busy}>
            Rename
          </button>
        </div>
      </form>
    </Modal>
  );
}
