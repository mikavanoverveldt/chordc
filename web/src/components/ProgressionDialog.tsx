import { useState } from "react";
import { useEditor } from "../app/store";
import { KEY_CHOICES, PROGRESSIONS, keyAt, parseKey, placeBlock, writeProgression } from "../lib/progressions";
import { Modal } from "./Modal";

/** Pick a common progression and see its chords in the chart's key before writing them. */
export function ProgressionDialog({ onClose }: { onClose: () => void }) {
  const editor = useEditor();
  const german = editor.compileOptions.note_reading === "german";
  // German names: H is B natural, B is B flat.
  const choices = german ? KEY_CHOICES.map((name) => name.replace(/^B(b?)/, (_, flat) => (flat ? "B" : "H"))) : KEY_CHOICES;
  // "" when the chart names no key; "A minor" and the like select their short form.
  const [chartKey] = useState(() => {
    const view = editor.editorRef.current;
    const name = view ? keyAt(view.getValue(), view.getCursorLine()) : "";
    const found = parseKey(name, german);
    if (!found) return "";
    return choices.find((choice) => JSON.stringify(parseKey(choice, german)) === JSON.stringify(found)) ?? name;
  });
  const [keyName, setKeyName] = useState(chartKey || "C");
  const [id, setId] = useState(PROGRESSIONS[0].id);
  const key = parseKey(keyName, german)!;
  const written = writeProgression(PROGRESSIONS.find((item) => item.id === id)!, key, german);

  const insert = () => {
    const view = editor.editorRef.current;
    onClose();
    if (!view) return;
    const { start, end, text } = placeBlock(view.getValue(), view.getCursorLine(), written.text);
    view.replaceRange(start, end, text);
    view.focus();
  };

  return (
    <Modal title="Insert progression" onClose={onClose} testId="progression-dialog" initialFocus="input:checked">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          insert();
        }}
      >
        <label className="form-field">
          <span>{chartKey ? "Key" : "Key (the chart names none)"}</span>
          <select value={keyName} onChange={(event) => setKeyName(event.target.value)}>
            {!choices.includes(keyName) && <option value={keyName}>{keyName}</option>}
            {choices.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <fieldset className="progression-list">
          <legend className="sr-only">Progression</legend>
          {PROGRESSIONS.map((item) => (
            <label key={item.id}>
              <input type="radio" name="progression" checked={id === item.id} onChange={() => setId(item.id)} />
              <span>{item.name}</span>
              <small>{writeProgression(item, key, german).numerals}</small>
            </label>
          ))}
        </fieldset>
        <pre className="progression-preview" aria-label="Preview" aria-live="polite">
          {written.text}
        </pre>
        <p className="progression-note">
          {written.relative ? `Written from the relative key, ${written.relative}.` : " "}
        </p>
        <div className="modal-actions">
          <button type="button" className="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="button primary">Insert</button>
        </div>
      </form>
    </Modal>
  );
}
