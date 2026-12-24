import { useEditor } from "../app/store";
import { useDesktop } from "../lib/desktop";
import { browserHost } from "../lib/host";
import { FolderOpenIcon } from "./icons";

/**
 * The library's name.  A button that opens the storage dialog when Google Drive
 * is on offer; otherwise, in the desktop app, one that switches folders.
 */
export function FolderButton({ folder, className }: { folder: string; className: string }) {
  const editor = useEditor();
  const desktop = useDesktop();
  const storage = Boolean(browserHost) || editor.inDrive || editor.driveStatus?.available === true;
  // The browser build's folder is internal: never shown.
  const name = browserHost ? "This browser" : folder.split(/[\\/]/).filter(Boolean).pop();

  const content = (
    <>
      <FolderOpenIcon />
      <span className="folder-path">
        {editor.inDrive ? "Google Drive" : name}
      </span>
    </>
  );
  if (!storage && !desktop?.pick_folder) {
    return <div className={className} title={folder}>{content}</div>;
  }
  return (
    <button
      type="button"
      className={className}
      title={`${browserHost && !editor.inDrive ? name : folder}\nSwitch library ${editor.inDrive ? "storage" : "folder"}…`}
      onClick={() => (storage ? editor.openStorage() : void desktop?.pick_folder?.())}
    >
      {content}
    </button>
  );
}
