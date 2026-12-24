/** "I play": a transposing instrument reads every song in its own written key. */
import { prettyKey } from "./SongList";
import type { ViewItem } from "./viewOptions";

export const instrumentItem: ViewItem = {
  id: "instrument",
  label: "I play",
  type: "choice",
  choices: [
    { value: "concert", label: "Concert" },
    { value: "Bb", label: "B♭ (trumpet, tenor)" },
    { value: "Eb", label: "E♭ (alto, bari)" },
    { value: "F", label: "F (horn)" },
  ],
  compile: (value) => (["Bb", "Eb", "F"].includes(value) ? { instrument: value } : {}),
};

/** "Concert F – your G". */
export function BothKeys({ concert, written }: { concert: string; written: string }) {
  return (
    <>
      <span className="viewer-key-word">Concert</span> {prettyKey(concert)}
      <span className="viewer-key-word"> – your</span>
      <span className="viewer-key-arrow" aria-hidden="true"> →</span> <strong>{prettyKey(written)}</strong>
    </>
  );
}
