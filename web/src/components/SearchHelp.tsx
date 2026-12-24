/** The "?" in the library search box: what can be typed there. */
import { useState, type RefObject } from "react";
import { ContextMenu } from "./ContextMenu";

const OPERATORS = [
  ["key:", "key:G · key"],
  ["artist:", 'artist:"Bill Withers" · artist'],
  ["capo:", "capo:0 · capo fret, 0 is none"],
  ["tempo:", "tempo:90-120 · beats per minute"],
  ["folder:", "folder:jazz · folder"],
  ["has:lyrics", "has:lyrics · has a lyrics page"],
];

export function SearchHelp({
  input,
  onInsert,
}: {
  input: RefObject<HTMLInputElement | null>;
  onInsert: (operator: string) => void;
}) {
  const [at, setAt] = useState<{ x: number; y: number } | null>(null);
  return (
    <>
      <button
        type="button"
        className="home-search-help"
        aria-label="Search operators"
        title="Search operators"
        aria-haspopup="menu"
        aria-expanded={at !== null}
        onClick={(event) => {
          const box = event.currentTarget.getBoundingClientRect();
          setAt({ x: box.left, y: box.bottom + 8 });
        }}
      >
        ?
      </button>
      {at && (
        <ContextMenu
          {...at}
          label="Search operators"
          items={OPERATORS.map(([operator, label]) => ({
            id: operator,
            label,
            run: () => {
              onInsert(operator);
              // After the menu has handed focus back to the button.
              window.setTimeout(() => input.current?.focus());
            },
          }))}
          onClose={() => setAt(null)}
        />
      )}
    </>
  );
}
