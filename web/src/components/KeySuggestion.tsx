import { useEditor } from "../app/store";
import { applyFrontMatter, parseFrontMatter } from "../lib/frontmatter";

/** "Looks like G" for a chart without a key; pressing a name writes `key:`. */
export function KeySuggestion() {
  const editor = useEditor();
  const tab = editor.activeTab;
  const [best, ...others] = editor.compile?.keySuggestions ?? [];
  // The last compile may still be another tab's, or older than a written key.
  if (!tab || !best || editor.compiledTabId !== tab.id || parseFrontMatter(tab.source).fields.key) {
    return null;
  }
  const button = (key: string, text: string) => (
    <button
      key={key}
      type="button"
      className="status-key"
      aria-label={`${text}: set the key to ${key}`}
      title={`Write "key: ${key}" in the chart`}
      onClick={() => editor.applySource(applyFrontMatter(tab.source, { key }), `Key set to ${key}`)}
    >
      {text}
    </button>
  );
  return (
    <span className="status-keys" role="group" aria-label="Suggested key">
      {button(best, `Looks like ${best}`)}
      {others.length > 0 && <span className="status-keys-or">or</span>}
      {others.map((key) => button(key, key))}
    </span>
  );
}
