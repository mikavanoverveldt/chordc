import { hasTag } from "../../lib/tags";

const SHOWN = 2;

/** A row's tags; a click shows only the charts that carry one. */
export function TagChips({
  tags = [],
  active,
  onPick,
}: {
  tags?: string[];
  /** The tag being filtered on, "" for none. */
  active: string;
  onPick: (tag: string) => void;
}) {
  if (!tags.length) return null;
  // The filtered tag is never folded into the "+n".
  const ordered = [...tags].sort((a, b) => Number(hasTag([active], b)) - Number(hasTag([active], a)));
  const rest = ordered.slice(SHOWN);
  return (
    <span className="home-tags">
      {ordered.slice(0, SHOWN).map((tag) => (
        <button
          key={tag}
          type="button"
          className="home-tag"
          aria-label={`Filter by tag ${tag}`}
          aria-pressed={hasTag([active], tag)}
          title={hasTag([active], tag) ? "Show every tag" : `Show charts tagged ${tag}`}
          // Its clicks, keys and drags are not the row's.
          draggable
          onDragStart={(event) => {
            event.preventDefault();
            event.stopPropagation();
          }}
          onClick={(event) => {
            event.stopPropagation();
            onPick(tag);
          }}
          onDoubleClick={(event) => event.stopPropagation()}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") event.stopPropagation();
          }}
        >
          {tag}
        </button>
      ))}
      {rest.length > 0 && (
        <span className="home-tag-more" title={rest.join(", ")}>
          +{rest.length}
          <span className="sr-only"> more tags: {rest.join(", ")}</span>
        </span>
      )}
    </span>
  );
}
