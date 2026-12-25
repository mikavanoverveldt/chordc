import { Fragment, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { api } from "../api/client";
import { useEditor } from "../app/store";
import {
  applyEdits,
  chordNames,
  noteNames,
  parseShape,
  shapeText,
  shapeToken,
  soundingNotes,
  type Shape,
  type VoicingResponse,
} from "../lib/defineDiagram";
import { Modal } from "./Modal";

const ROWS = 5;
const LAST_START = 11;

/** The first fret row that shows `shape`. */
function startFor(shape: Shape) {
  const used = shape.filter((fret): fret is number => Boolean(fret));
  if (!used.length || Math.max(...used) <= ROWS) return 1;
  return Math.min(Math.min(...used), LAST_START);
}

/** A thumbnail of a ready-made shape, drawn like the printed diagram. */
function ShapeThumb({ frets }: { frets: string }) {
  const shape = parseShape(frets);
  const start = startFor(shape);
  const gap = 8;
  const width = (shape.length - 1) * gap;
  return (
    <svg viewBox={`-14 -10 ${width + 20} 60`} width={width + 20} height={60} aria-hidden="true">
      {[0, 1, 2, 3, 4, 5].map((row) => (
        <path key={row} d={`M0 ${row * 10}H${width}`} strokeWidth={row === 0 && start === 1 ? 2.5 : 0.6} />
      ))}
      {shape.map((fret, string) => (
        <Fragment key={string}>
          <path d={`M${string * gap} 0V50`} strokeWidth={0.6} />
          {fret === null && <text x={string * gap} y={-3}>x</text>}
          {fret === 0 && <text x={string * gap} y={-3}>o</text>}
          {fret !== null && fret >= start && fret < start + ROWS && (
            <circle cx={string * gap} cy={(fret - start) * 10 + 5} r={3.2} />
          )}
        </Fragment>
      ))}
      {start > 1 && <text x={-8} y={8}>{start}</text>}
    </svg>
  );
}

/** "Edit diagram…": click a shape for the chord at `line`/`column` and write its `///` line. */
export function DiagramEditor({ line, column, onClose }: { line: number; column: number; onClose: () => void }) {
  const editor = useEditor();
  const [source] = useState(() => editor.editorRef.current?.getValue() ?? "");
  const request = useRef({ options: editor.compileOptions, toast: editor.toast, onClose });
  const [info, setInfo] = useState<VoicingResponse | null>(null);
  const [shape, setShape] = useState<Shape>([]);
  const [start, setStart] = useState(1);
  const [fingering, setFingering] = useState("");
  const [showHere, setShowHere] = useState(true);
  /** The one tabbable cell; row -1 is the open / muted row above the nut. */
  const [at, setAt] = useState({ string: 0, row: -1 });
  const boardRef = useRef<HTMLDivElement | null>(null);

  const pick = (frets: string, fingers: string | null) => {
    const next = parseShape(frets);
    setShape(next);
    setStart(startFor(next));
    setFingering(fingers ?? "");
  };

  useEffect(() => {
    let live = true;
    const { options, toast, onClose: close } = request.current;
    api.voicing(source, line, column, options).then(
      (data) => {
        if (!live) return;
        const first = data.current ?? data.voicings[0];
        pick(first?.frets ?? "x".repeat(data.tuning.length), first?.fingering ?? null);
        setInfo(data);
      },
      (error: Error) => {
        if (!live) return;
        toast(error.message, "warn");
        close();
      },
    );
    return () => {
      live = false;
    };
  }, [source, line, column]);

  useEffect(() => {
    if (info) boardRef.current?.querySelector<HTMLElement>('[tabindex="0"]')?.focus();
  }, [info]);

  if (!info) {
    return (
      <Modal title="Edit diagram" onClose={onClose} testId="diagram-editor">
        <p role="status">Looking up the chord…</p>
      </Modal>
    );
  }

  const strings = info.tuning.length;
  const notes = noteNames(info.target);
  const openNames = noteNames();
  const stringName = (string: number) =>
    `String ${strings - string} (${openNames[info.tuning[string] % 12]})`;
  const names = chordNames(shape, info.tuning, info.qualities, info.target);
  const sounding = soundingNotes(shape, info.tuning).map((note) => notes[note % 12]);
  // A ukulele shape for C/E is named C.
  const matches =
    names[0] === info.target ||
    (info.tuning[0] > info.tuning[1] && info.target.startsWith(`${names[0]}/`));
  const fingersValid = !fingering || new RegExp(`^[0-4tx]{${strings}}$`, "i").test(fingering);
  const canSave = sounding.length > 0 && fingersValid;
  const token = shapeToken(shape, fingersValid ? fingering : "");
  const rows = Array.from({ length: ROWS }, (_, row) => start + row);
  const outside = shape.some((fret) => fret && (fret < start || fret >= start + ROWS));

  const set = (string: number, fret: number | null) => {
    setShape(shape.map((old, index) => (index === string ? fret : old)));
    // Finger numbers belong to the shape they were written for.
    setFingering("");
  };

  const onBoardKey = (event: KeyboardEvent) => {
    const step = {
      ArrowLeft: [-1, 0],
      ArrowRight: [1, 0],
      ArrowUp: [0, -1],
      ArrowDown: [0, 1],
    }[event.key];
    if (step) {
      event.preventDefault();
      const next = {
        string: Math.max(0, Math.min(strings - 1, at.string + step[0])),
        row: Math.max(-1, Math.min(ROWS - 1, at.row + step[1])),
      };
      setAt(next);
      boardRef.current?.querySelector<HTMLElement>(`[data-cell="${next.string}:${next.row}"]`)?.focus();
    } else if (event.key === "x" || event.key === "o") {
      event.preventDefault();
      set(at.string, event.key === "x" ? null : 0);
    }
  };

  const cell = (string: number, row: number) => ({
    type: "button" as const,
    "data-cell": `${string}:${row}`,
    tabIndex: at.string === string && at.row === row ? 0 : -1,
    onFocus: () => setAt({ string, row }),
  });

  const save = (event: FormEvent) => {
    event.preventDefault();
    if (!canSave) return;
    const handle = editor.editorRef.current;
    if (!handle || handle.getValue() !== source) {
      editor.toast("The chart changed while this was open. Try again.", "warn");
      onClose();
      return;
    }
    const edits = [{ edit: info.edit, text: token }];
    if (info.dot && showHere && !info.diagramsOff) edits.push({ edit: info.dot, text: "." });
    const next = applyEdits(source, edits);
    // Replace only what differs: one undo step, and folds elsewhere stay.
    let head = 0;
    while (head < source.length && source[head] === next[head]) head += 1;
    let tail = 0;
    const room = Math.min(source.length, next.length) - head;
    while (tail < room && source[source.length - 1 - tail] === next[next.length - 1 - tail]) tail += 1;
    handle.replaceRange(head, source.length - tail, next.slice(head, next.length - tail));
    const added = info.edit.insert && info.edit.line <= line ? info.edit.after.split("\n").length : 0;
    editor.jumpToLine(line + added, column + 1);
    editor.toast(`Diagram saved for ${info.name}`, "success");
    onClose();
  };

  return (
    <Modal title={`Diagram for ${info.name}`} onClose={onClose} testId="diagram-editor">
      <form className="diagram-editor" onSubmit={save}>
        {info.name.replace(/'+$/, "") !== info.written.replace(/'+$/, "") && (
          <p className="diagram-note">
            This sheet draws {info.written} as {info.name}, so the shape is saved for {info.name}.
          </p>
        )}
        {info.voicings.length > 0 && (
          <div className="voicing-list" role="group" aria-label="Ready-made shapes">
            {info.voicings.map((voicing) => (
              <button
                key={voicing.frets}
                type="button"
                className="button voicing"
                aria-label={`${voicing.label}: ${voicing.frets}`}
                aria-pressed={shapeText(shape) === voicing.frets.toLowerCase()}
                onClick={() => pick(voicing.frets, voicing.fingering)}
              >
                <ShapeThumb frets={voicing.frets} />
                <span>{voicing.label}</span>
              </button>
            ))}
          </div>
        )}

        <div
          ref={boardRef}
          className="fretboard"
          role="group"
          aria-label="Fretboard. Arrow keys move, Enter places a dot, x mutes, o opens a string."
          style={{ gridTemplateColumns: `2em repeat(${strings}, minmax(0, 44px))` }}
          onKeyDown={onBoardKey}
        >
          <span />
          {shape.map((fret, string) => (
            <button
              key={string}
              {...cell(string, -1)}
              className="fret-top"
              aria-label={`${stringName(string)}: ${fret === null ? "muted" : fret === 0 ? "open" : `fret ${fret}`}`}
              onClick={() => set(string, fret === null ? 0 : fret === 0 ? null : 0)}
            >
              {fret === null ? "×" : fret === 0 ? "○" : ""}
            </button>
          ))}
          {rows.map((fret, row) => (
            <Fragment key={fret}>
              <span className="fret-number" aria-hidden="true">{fret}</span>
              {shape.map((chosen, string) => (
                <button
                  key={string}
                  {...cell(string, row)}
                  className={`fret-cell${fret === 1 ? " at-nut" : ""}`}
                  aria-label={`${stringName(string)}, fret ${fret}`}
                  aria-pressed={chosen === fret}
                  onClick={() => set(string, chosen === fret ? 0 : fret)}
                />
              ))}
            </Fragment>
          ))}
          <span />
          {info.tuning.map((note, string) => (
            <span key={string} className="string-name" aria-hidden="true">{openNames[note % 12]}</span>
          ))}
        </div>
        <div className="fret-position">
          <button
            type="button"
            className="button small"
            aria-label="Show lower frets"
            disabled={start <= 1}
            onClick={() => setStart(start - 1)}
          >
            −
          </button>
          <span aria-live="polite">
            Frets {start}–{start + ROWS - 1}
            {outside && " (some dots are outside)"}
          </span>
          <button
            type="button"
            className="button small"
            aria-label="Show higher frets"
            disabled={start >= LAST_START}
            onClick={() => setStart(start + 1)}
          >
            +
          </button>
        </div>

        <div className="diagram-makes" role="status">
          <strong>
            {names.length
              ? `Makes ${names[0]}${matches ? "" : `, not ${info.target}`}`
              : sounding.length
                ? "No chord name for these notes"
                : "Click the fretboard to place notes"}
          </strong>
          <span>
            {sounding.join(" ")}
            {names.length > 1 && ` · also ${names.slice(1, 3).join(", ")}`}
          </span>
        </div>

        <label className="form-field">
          <span>Fingers (optional), one per string: 0–4, T or x</span>
          <input
            value={fingering}
            maxLength={strings}
            autoCapitalize="off"
            autoCorrect="off"
            spellCheck={false}
            aria-invalid={!fingersValid}
            onChange={(event) => setFingering(event.target.value)}
          />
        </label>
        {info.diagramsOff ? (
          <p className="diagram-note">Diagrams are switched off in Sheet options, so the sheet will not draw it.</p>
        ) : (
          info.dot && (
            <label className="diagram-show">
              <input type="checkbox" checked={showHere} onChange={(event) => setShowHere(event.target.checked)} />
              Show it above this chord
            </label>
          )
        )}
        <p className="diagram-note">
          {canSave ? (
            <>
              {info.edit.insert ? "Adds" : "Changes"} the line{" "}
              <code data-testid="diagram-line">{(info.edit.before + token + info.edit.after).trim()}</code>
              , used for every {info.name} it covers.
            </>
          ) : fingersValid ? (
            "Every string is muted."
          ) : (
            `Fingers needs ${strings} characters: 0–4, T or x.`
          )}
        </p>
        <div className="modal-actions">
          <button type="button" className="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="button primary" disabled={!canSave}>Save diagram</button>
        </div>
      </form>
    </Modal>
  );
}
