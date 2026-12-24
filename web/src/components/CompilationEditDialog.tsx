import { Modal } from "./Modal";

/** Asked before editing a song that a compilation shares with the library. */
export function CompilationEditDialog({
  song,
  compilation,
  busy,
  onClose,
  onOriginal,
  onCopy,
}: {
  song: string;
  compilation: string;
  busy: boolean;
  onClose: () => void;
  onOriginal: () => void;
  onCopy: () => void;
}) {
  const choices = [
    { label: "Edit original", detail: "Changes show everywhere this song is used.", run: onOriginal },
    { label: "Create a copy", detail: "Only for this compilation. The original stays as it is.", run: onCopy },
  ];
  return (
    <Modal
      title="Edit this song"
      // A copy being written cannot be called off.
      onClose={busy ? () => {} : onClose}
      testId="compilation-edit-dialog"
    >
      <p>
        <strong>{song}</strong> is in the compilation <strong>{compilation}</strong>.
      </p>
      <div className="conflict-choices">
        {choices.map((choice, index) => (
          <button
            key={choice.label}
            type="button"
            className={`button ${index === 0 ? "primary" : ""}`}
            aria-label={choice.label}
            aria-describedby={`edit-choice-${index}`}
            disabled={busy}
            onClick={choice.run}
          >
            <strong>{choice.label}</strong>
            <span id={`edit-choice-${index}`}>{choice.detail}</span>
          </button>
        ))}
      </div>
      <div className="modal-actions">
        <button type="button" className="button" disabled={busy} onClick={onClose}>
          Cancel
        </button>
      </div>
    </Modal>
  );
}
