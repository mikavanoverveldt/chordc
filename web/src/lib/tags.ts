/**
 * Chart tags: a `tags: wedding, swing` front-matter line.
 *
 * The block is found the way the parser finds it (comment lines may precede
 * it), and only the tags line is rewritten.
 */
const TAGS_LINE = /^(\s*tags\s*:[ \t]*)(.*?)(\r*)$/i;
const COMMENT = /(^|\s)#(\s.*)?$/;

const lower = (tag: string) => tag.toLowerCase();

export const hasTag = (tags: string[] | undefined, tag: string) =>
  Boolean(tags?.some((item) => lower(item) === lower(tag)));

/** Mirrors `split_tags` in service.py. */
export function splitTags(value: string): string[] {
  const tags = new Map<string, string>();
  for (const item of value.replace(COMMENT, "").split(",")) {
    const tag = item.trim().replace(/\s+/g, " ").replace(/^[[\]"'# ]+|[[\]"' ]+$/g, "");
    if (tag && !tags.has(lower(tag))) tags.set(lower(tag), tag);
  }
  return [...tags.values()];
}

/** Every tag in the charts, once each, A to Z. */
export function allTags(charts: { tags?: string[] }[]): string[] {
  return splitTags(charts.flatMap((chart) => chart.tags ?? []).join(",")).sort((a, b) =>
    a.localeCompare(b),
  );
}

function frontMatter(lines: string[]) {
  let start = 0;
  while (start < lines.length && /^(#|$)/.test(lines[start].trim())) start += 1;
  if (lines[start]?.trim() !== "---") return null;
  const end = lines.findIndex((line, index) => index > start && line.trim() === "---");
  if (end < 0) return null;
  const found: number[] = [];
  for (let index = start + 1; index < end; index += 1) {
    if (TAGS_LINE.test(lines[index])) found.push(index);
  }
  return { start, end, found };
}

export function chartTags(source: string): string[] {
  const lines = source.split("\n");
  // As in the parser, the last `tags:` line wins.
  const last = frontMatter(lines)?.found.at(-1);
  return last === undefined ? [] : splitTags(TAGS_LINE.exec(lines[last])![2]);
}

/** `source` with tags added and removed; unchanged if nothing differs. */
export function editTags(source: string, add: string[], remove: string[]): string {
  const before = chartTags(source);
  const after = splitTags(
    [...before.filter((tag) => !hasTag(remove, tag)), ...add].join(","),
  );
  if (after.join() === before.join()) return source;

  const lines = source.split("\n");
  const block = frontMatter(lines);
  const eol = source.includes("\r\n") ? "\r" : "";
  const value = after.join(", ");
  if (!block) return [`---${eol}`, `tags: ${value}${eol}`, `---${eol}`, eol, ...lines].join("\n");

  const { start, end, found } = block;
  const last = found.at(-1);
  let line = `tags: ${value}${eol}`;
  if (last !== undefined) {
    const [, prefix, old, cr] = TAGS_LINE.exec(lines[last])!;
    const comment = COMMENT.exec(old)?.[0] ?? "";
    line = `${prefix.trimEnd()} ${value}${comment && ` ${comment.trim()}`}${cr}`;
  }
  const inside = lines.slice(start + 1, end);
  const kept = inside.filter((_, index) => !found.includes(start + 1 + index));
  if (value) kept.splice(last === undefined ? kept.length : last - start - found.length, 0, line);
  // A block that held only tags goes, with the blank line after it.
  if (!kept.length) {
    const rest = lines.slice(end + 1);
    if (rest.length > 1 && !rest[0].trim()) rest.shift();
    return [...lines.slice(0, start), ...rest].join("\n");
  }
  return [...lines.slice(0, start + 1), ...kept, ...lines.slice(end)].join("\n");
}

/** Tags the library last showed, for completion in the editor. */
export let knownTags: string[] = [];
export function rememberTags(tags: string[]) {
  knownTags = tags;
}

/** Completions for the text before the cursor, if it is on a `tags:` line. */
export function tagCompletions(line: string): string[] | null {
  const match = /^\s*tags\s*:(.*)$/i.exec(line);
  if (!match) return null;
  // The word being typed is not yet one of the line's tags.
  const taken = splitTags(match[1].slice(0, match[1].lastIndexOf(",") + 1));
  return knownTags.filter((tag) => !hasTag(taken, tag));
}
