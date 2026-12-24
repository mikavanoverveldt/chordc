import { Fragment, useEffect, useState } from "react";
import { api } from "../api/client";
import type { CapoResponse } from "../api/types";
import { useEditor } from "../app/store";
import { applyFrontMatter, parseFrontMatter } from "../lib/frontmatter";

/** Capo frets ranked by open-chord friendliness; picking one applies it. */
export function CapoFinder({ source }: { source: string }) {
  const editor = useEditor();
  const [frets, setFrets] = useState<CapoResponse["frets"] | null>(null);
  const [error, setError] = useState("");
  // What changes the shapes; the object's identity changes too often to depend on.
  const options = JSON.stringify(editor.compileOptions);
  useEffect(() => {
    let stale = false;
    api.capo(source, JSON.parse(options)).then(
      (result) => { if (!stale) { setFrets(result.frets); setError(""); } },
      (reason: Error) => { if (!stale) setError(reason.message); },
    );
    return () => { stale = true; };
  }, [source, options]);

  if (error) return <p className="capo-note" role="alert">{error}</p>;
  if (!frets) return <p className="capo-note" role="status">Finding…</p>;
  if (!frets.length) return <p className="capo-note" role="status">No chords in this chart yet.</p>;

  const fields = parseFrontMatter(source).fields;
  // A capo without capo shapes is none of these rankings: the chords print as written.
  const shapesOn = Boolean(editor.options.capo_shapes ?? editor.effective?.options.capo_shapes?.value);
  const current = !Number(fields.capo || 0) ? 0 : shapesOn ? Number(fields.capo) : null;

  const apply = (fret: number) => {
    const text = editor.editorRef.current?.getValue() ?? source;
    const updated = applyFrontMatter(text, { capo: fret ? String(fret) : "" });
    if (updated !== text) editor.applySource(updated, fret ? `Capo ${fret} applied` : "Capo removed");
    if (fret) editor.setOption("capo_shapes", true);
    else editor.resetOption("capo_shapes");
  };

  return <>
    <p className="capo-note">Easiest first, reading your chords as the sounding pitch. Barre chords are underlined.</p>
    <ul className="capo-list" aria-label="Capo frets, easiest first">
      {frets.map(({ capo, shapes }) => (
        <li key={capo}>
          <button type="button" aria-current={capo === current || undefined} onClick={() => apply(capo)}>
            <strong>{capo ? `Capo ${capo}` : "No capo"}</strong>
            <span>{shapes.map(({ name, level }) => <Fragment key={name}>{level
              ? <u>{name}<span className="sr-only"> (barre)</span></u>
              : name}{" "}</Fragment>)}</span>
          </button>
        </li>
      ))}
    </ul>
  </>;
}
