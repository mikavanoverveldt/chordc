import { useState } from "react";
import { useEditor } from "../app/store";
import { api } from "../api/client";
import type { LibraryChart } from "../api/types";
import { compileOptionsFor } from "../app/compile";
import { isDirty, makeTab } from "../app/tabs";
import { applyFrontMatter, parseFrontMatter } from "../lib/frontmatter";
import { Modal } from "./Modal";

const KEY_NAME = /^[A-H][#b♯♭]?(m|min|-)?$/;
const HINTS = { sure: "Sure", likely: "Likely", unsure: "Unsure" };

/** `source` with `key:` set; comment lines above the front matter stay there. */
export function withKey(source: string, key: string): string {
  const head = source.match(/^(?:[ \t]*(?:#.*)?\r?\n)*(?=[ \t]*---)/)?.[0] ?? "";
  return head + applyFrontMatter(source.slice(head.length), { key });
}

export function MissingKeysDialog({
  charts,
  onClose,
  onWritten,
}: {
  /** The charts without a key. */
  charts: LibraryChart[];
  onClose: () => void;
  onWritten: () => void;
}) {
  const editor = useEditor();
  const [rows, setRows] = useState(() =>
    [...charts].sort((a, b) => a.title.localeCompare(b.title)).map((chart) => ({
      chart,
      key: chart.guess?.key ?? "",
      // A doubtful proposal is for the player to tick.
      ticked: Boolean(chart.guess) && chart.guess?.confidence !== "unsure",
    })),
  );
  const [busy, setBusy] = useState(false);
  // Writing under unsaved text would only raise a conflict later.
  const unsaved = new Set(editor.tabs.filter((tab) => isDirty(tab)).map((tab) => tab.path));
  const chosen = rows.filter((row) => row.ticked && !unsaved.has(row.chart.path));
  const invalid = chosen.some((row) => !KEY_NAME.test(row.key.trim()));
  const change = (path: string, patch: { key?: string; ticked?: boolean }) =>
    setRows((all) => all.map((row) => (row.chart.path === path ? { ...row, ...patch } : row)));

  const write = async () => {
    setBusy(true);
    const failures: string[] = [];
    let written = 0;
    for (const { chart, key } of chosen) {
      try {
        const file = await api.readFile(chart.path);
        // It may have been given a key since the list was made.
        if (parseFrontMatter(file.source.replace(/^(?:[ \t]*(?:#.*)?\r?\n)+/, "")).fields.key) continue;
        const next = withKey(file.source, key.trim());
        const pdf = editor.inDrive && editor.preferences.drivePdf;
        await api.writeFile(
          chart.path,
          next,
          file.revision,
          ...(pdf
            ? [{
                options: compileOptionsFor(makeTab(chart.path, chart.path, next), editor.preferences),
                pdf: true as const,
              }]
            : []),
        );
        written += 1;
      } catch (failure) {
        failures.push(`${chart.name}: ${(failure as Error).message}`);
      }
    }
    const done = `Added the key to ${written} chart${written === 1 ? "" : "s"}`;
    if (failures.length) editor.toast(`${done}. Failed: ${failures.join("; ")}`, "error");
    else editor.toast(done, "success");
    onWritten();
    onClose();
  };

  return (
    // Closing would look like cancelling while the charts are still written.
    <Modal title="Fill in missing keys" onClose={() => { if (!busy) onClose(); }} testId="missing-keys-dialog">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (!busy && chosen.length && !invalid) void write();
        }}
      >
        <p className="muted">Proposed from the chords. Only ticked charts are changed.</p>
        <ul className="missing-keys">
          {rows.map(({ chart, key, ticked }) => {
            const { guess } = chart;
            const blocked = unsaved.has(chart.path);
            const other = guess?.other && (key === guess.other ? guess.key : guess.other);
            return (
              <li key={chart.path}>
                <label>
                  <input
                    type="checkbox"
                    checked={ticked && !blocked}
                    disabled={blocked}
                    onChange={(event) => change(chart.path, { ticked: event.target.checked })}
                  />
                  <span title={chart.path}>
                    {chart.title}
                    {chart.folder && <small>{chart.folder}</small>}
                  </span>
                </label>
                <input
                  type="text"
                  value={key}
                  disabled={blocked}
                  aria-label={`Key for ${chart.title}`}
                  aria-invalid={ticked && !KEY_NAME.test(key.trim())}
                  placeholder="Key"
                  maxLength={5}
                  autoCapitalize="off"
                  autoCorrect="off"
                  spellCheck={false}
                  onChange={(event) =>
                    change(chart.path, { key: event.target.value, ticked: Boolean(event.target.value.trim()) })
                  }
                />
                <span className={`missing-keys-hint is-${guess?.confidence ?? "none"}`}>
                  {blocked ? "Unsaved in editor" : guess ? HINTS[guess.confidence] : "No chords"}
                  {!blocked && other && (
                    <button
                      type="button"
                      aria-label={`Use ${other} for ${chart.title}`}
                      onClick={() => change(chart.path, { key: other, ticked: true })}
                    >
                      or {other}
                    </button>
                  )}
                </span>
              </li>
            );
          })}
        </ul>
        {invalid && <p className="text-error" role="alert">Write keys like C, Bb or F#m.</p>}
        <div className="modal-actions">
          <button type="button" className="button" disabled={busy} onClick={onClose}>Cancel</button>
          <button type="submit" className="button primary" disabled={busy || !chosen.length || invalid}>
            Add key to {chosen.length} chart{chosen.length === 1 ? "" : "s"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
