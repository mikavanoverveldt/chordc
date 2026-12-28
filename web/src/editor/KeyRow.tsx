import { useEditor } from "../app/store";
import { ChevronDownIcon, SearchIcon } from "../components/icons";

/** Chart syntax buried in phone keyboards, most used first: [text, label]. */
const KEYS: [string, string][] = [
  ["-", "Hyphen: text line"],
  [":", "Colon: section"],
  ["#", "Sharp or comment"],
  ["/", "Slash"],
  ["_", "Underscore: split bar"],
  [".", "Full stop"],
  ["%", "Percent: repeat bar"],
  ["(", "Open parenthesis"],
  [")", "Close parenthesis"],
  ['"', "Quote"],
  ["|", "Bar line"],
  ["  ", "Two spaces: next column"],
  ["[", "Open bracket"],
  ["]", "Close bracket"],
  ["<", "Less than: push or left float"],
  [">", "Greater than: right float"],
  [";", "Semicolon: literal line"],
  ["=", "Equals: delimited section"],
  [",", "Comma: stroke"],
  ["$", "Dollar: segno"],
  ["^", "Caret: tie"],
  ["*", "Asterisk: blank chord"],
  ["+", "Plus: page break"],
  ["~", "Tilde: chords above words"],
];

/** Touch only: sits above the on-screen keyboard and never takes focus from the editor. */
export function KeyRow({ onInsertMenu }: { onInsertMenu: () => void }) {
  const editor = useEditor();
  const view = () => editor.editorRef.current;
  return (
    <div
      className="key-row"
      role="toolbar"
      aria-label="Chart keys"
      onPointerDown={(event) => event.preventDefault()}
      onMouseDown={(event) => event.preventDefault()}
    >
      <button type="button" aria-label="Undo" onClick={() => view()?.undo()}>
        ↶
      </button>
      <div className="key-row-scroll">
        {KEYS.map(([text, label]) => (
          <button key={text} type="button" aria-label={label} onClick={() => editor.insertText(text)}>
            {text.trim() || "␣␣"}
          </button>
        ))}
        <button type="button" aria-label="Redo" onClick={() => view()?.redo()}>
          ↷
        </button>
        <button type="button" onClick={onInsertMenu}>
          Insert
        </button>
        <button type="button" aria-label="Comment or uncomment lines" onClick={() => view()?.toggleComment()}>
          # line
        </button>
        <button type="button" aria-label="Format source" onClick={() => view()?.formatSource()}>
          Format
        </button>
        <button type="button" aria-label="Hear chord at cursor" onClick={() => view()?.hearChord()}>
          ♪
        </button>
        <button type="button" aria-label="Rename chord" onClick={() => view()?.renameChord()}>
          Rename
        </button>
        <button type="button" onClick={() => view()?.transpose(-1)}>
          Transpose −1
        </button>
        <button type="button" onClick={() => view()?.transpose(1)}>
          Transpose +1
        </button>
        <button type="button" aria-label="Find and replace" onClick={() => view()?.openSearch()}>
          <SearchIcon />
        </button>
      </div>
      <button type="button" aria-label="Hide keyboard" onClick={() => view()?.blur()}>
        <ChevronDownIcon />
      </button>
    </div>
  );
}
