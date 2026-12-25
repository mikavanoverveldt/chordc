import { useState } from "react";
import { useEditor } from "../app/store";
import type { LibraryChart } from "../api/types";
import { hasTag, splitTags } from "../lib/tags";
import { Modal } from "./Modal";

type Change = { path: string; add: string[]; remove: string[] };

/**
 * Add and remove tags on the selected charts.  A box is checked when every
 * chart has the tag and mixed when some do; a box left alone changes nothing.
 */
export function TagsDialog({
  charts,
  tags,
  onClose,
  onSaved,
}: {
  charts: LibraryChart[];
  /** Every tag in the library. */
  tags: string[];
  onClose: () => void;
  onSaved: () => unknown;
}) {
  const { retag, toast } = useEditor();
  const [wanted, setWanted] = useState<Record<string, boolean>>({});
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  const count = (tag: string) => charts.filter((chart) => hasTag(chart.tags, tag)).length;
  // Tags already on the selection first: they are the ones to remove.
  const listed = [...tags].sort((a, b) => Number(count(b) > 0) - Number(count(a) > 0));

  /** Writes each chart's change; returns what really changed. */
  const run = async (changes: Change[]) => {
    const done: Change[] = [];
    const failures: string[] = [];
    for (const { path, add, remove } of changes) {
      try {
        const { added, removed } = await retag(path, add, remove);
        if (added.length || removed.length) done.push({ path, add: added, remove: removed });
      } catch (failure) {
        failures.push(`${path}: ${(failure as Error).message}`);
      }
    }
    await onSaved();
    if (failures.length) toast(`Could not tag ${failures.join("; ")}`, "error");
    return done;
  };

  const save = async () => {
    // A new spelling of a known tag is that tag.
    const typed = splitTags(text).map((tag) => tags.find((known) => hasTag([known], tag)) ?? tag);
    const add = [...typed, ...tags.filter((tag) => wanted[tag] === true)];
    const remove = tags.filter((tag) => wanted[tag] === false && !hasTag(typed, tag));
    if (!add.length && !remove.length) return onClose();
    setBusy(true);
    const done = await run(charts.map(({ path }) => ({ path, add, remove })));
    onClose();
    if (!done.length) return;
    const undo = async () => {
      const back = await run(done.map((item) => ({ path: item.path, add: item.remove, remove: item.add })));
      if (back.length) toast("Tags put back", "success");
    };
    toast(`Updated tags on ${done.length} chart${done.length === 1 ? "" : "s"}`, "success", {
      label: "Undo",
      run: () => void undo(),
    });
  };

  return (
    <Modal
      title={charts.length === 1 ? `Tags for ${charts[0].title}` : `Tags for ${charts.length} charts`}
      onClose={onClose}
      testId="home-tags-dialog"
      initialFocus='[data-autofocus="tags"]'
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <label className="form-field">
          <span>New tag</span>
          <input
            data-autofocus="tags"
            list="home-tag-options"
            value={text}
            placeholder="wedding, swing"
            autoCapitalize="off"
            enterKeyHint="done"
            onChange={(event) => setText(event.target.value)}
          />
          <datalist id="home-tag-options">
            {tags.map((tag) => <option key={tag} value={tag} />)}
          </datalist>
        </label>
        {listed.length > 0 && (
          <fieldset className="tags-list">
            <legend className="sr-only">Tags in the library</legend>
            {listed.map((tag) => {
              const on = count(tag);
              const mixed = wanted[tag] === undefined && on > 0 && on < charts.length;
              return (
                <label key={tag} className="tags-option">
                  <input
                    type="checkbox"
                    ref={(box) => {
                      if (box) box.indeterminate = mixed;
                    }}
                    checked={wanted[tag] ?? on === charts.length}
                    onChange={(event) => setWanted({ ...wanted, [tag]: event.target.checked })}
                  />
                  <span>{tag}</span>
                  {mixed && <span className="tags-some">on {on} of {charts.length}</span>}
                </label>
              );
            })}
          </fieldset>
        )}
        <div className="modal-actions">
          <button type="button" className="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="button primary" disabled={busy}>Save</button>
        </div>
      </form>
    </Modal>
  );
}
