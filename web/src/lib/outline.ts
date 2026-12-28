/** The section outline: find the sections of a chart, move one, repeat one. */
import { isSectionLine } from "../editor/folds";
import { frontMatterLineCount } from "./frontmatter";

/** Fired on `window` to open the outline from a menu. */
export const OPEN_OUTLINE = "chordc:outline";

/** `line` is the heading (1-based); `start`..`end` are the 0-based lines that belong to it. */
export type Section = { title: string; line: number; start: number; end: number };

/** `:`, `=` or `@Name`, which prints a section again. */
const TITLE = /^\s*(?:(?:[biur]{1,4})?[:=]|@\s*\S)/;
const PAGE_TITLE = /^\s*\+(?!\s*\d)\s*\S/;
const BOXED_FLOAT = /^\s*[<>][biur]{0,4}[=:]/;
/** Lines that lead into what follows: comments, floats and `[A]` key changes. */
const LEAD = /^\s*(?:#(?!\s*chordc:)|[<>](?:[biur]{0,4}[-=:]|\s|$)|\[\s*[A-H][#b]?(?:m|-)?\s*\]\s*$)/;
/** Blank lines and lone page breaks sit between sections and stay where they are. */
const GAP = /^\s*\+?\s*$/;

function heading(text: string): string {
  const bare = text
    .trim()
    .replace(/^(?:\+\s*=?|[<>][biur]{0,4}[-=:]|(?:[biur]{1,4})?[:=]|@)/, "")
    .trim()
    .split(/\s{2,}|\t/)[0];
  return bare.replace(/^\[(.*)\]$/, "$1").replace(/:$/, "").replace(/[[\]]/g, "") || "(untitled)";
}

export function findSections(source: string): Section[] {
  const lines = source.split("\n");
  const found: Section[] = [];
  let block = false; // inside <<< >>> nothing is a heading
  let previous = -1;
  let afterFloat = false;
  for (let at = frontMatterLineCount(source); at < lines.length; at += 1) {
    const text = lines[at];
    if (block || text.trim().startsWith("<<<")) {
      block = !block || !text.trim().startsWith(">>>");
      continue;
    }
    const float = BOXED_FLOAT.test(text);
    if (!float && !TITLE.test(text) && !PAGE_TITLE.test(text) && !isSectionLine(text)) continue;
    // A title and a boxed label with no chords between them name one section.
    const empty = previous >= 0 && lines.slice(previous + 1, at).every((l) => !l.trim() || LEAD.test(l));
    if (float && empty) continue;
    if (empty && afterFloat) previous = found.pop()!.start - 1;
    afterFloat = float;
    let start = at;
    const floor = Math.max(previous + 1, frontMatterLineCount(source));
    while (start > floor && LEAD.test(lines[start - 1])) start -= 1;
    if (found.length) found[found.length - 1].end = start;
    found.push({ title: heading(text), line: at + 1, start, end: lines.length });
    previous = at;
  }
  return found;
}

/** Bars written in a section, from the compiled rows. */
export function barCount(section: Section, rows: { line: number; bars?: number }[]): number {
  return rows.reduce(
    (sum, row) => (row.line > section.start && row.line <= section.end ? sum + (row.bars ?? 0) : sum),
    0,
  );
}

type Bars = Parameters<typeof barCount>[1];

/** "7 bars (10 played)": written bars, and the played total when it differs (as the song map). */
export function barLabel(section: Section, rows: Bars, replays: Bars = []): string {
  const written = barCount(section, rows);
  if (!written) return "";
  const played = written + barCount(section, replays);
  return `${written} ${written === 1 ? "bar" : "bars"}${played === written ? "" : ` (${played} played)`}`;
}

/** A section's own lines and the gap after it. */
function split(lines: string[], section: Section) {
  let end = section.end;
  while (end > section.line && GAP.test(lines[end - 1])) end -= 1;
  return { body: lines.slice(section.start, end), gap: lines.slice(end, section.end) };
}

// Only the heading changes: a `+` line inside a `<<<` block is just text.

/** `+ Chorus` is a page break and a title; take the break off. */
const withoutBreak = (body: string[], at: number) =>
  body.map((line, index) =>
    index === at && PAGE_TITLE.test(line) ? line.replace(/^(\s*)\+(\s*=)?/, "$1=") : line,
  );

/** Join the break to a `=` title. `+ 2nd` would be read as chords, so that one gets its own line. */
function withBreak(body: string[], at: number): string[] {
  if (!/^\s*=(?!\s*\d)\s*\S/.test(body[at])) return ["+", ...body];
  return body.map((line, index) => (index === at ? line.replace("=", "+") : line));
}

/** Swap section `index` with its neighbour. Page breaks and spacing keep their place. */
export function moveSection(source: string, index: number, step: -1 | 1): string | null {
  const sections = findSections(source);
  const first = Math.min(index, index + step);
  if (!sections[index] || !sections[index + step]) return null;
  const lines = source.split("\n");
  const a = split(lines, sections[first]);
  const b = split(lines, sections[first + 1]);
  const at = (i: number) => sections[i].line - 1 - sections[i].start;
  /** Section `from`, with a page break only if the one in slot `to` had it. */
  const place = (from: number, to: number) => {
    const body = withoutBreak(split(lines, sections[from]).body, at(from));
    return PAGE_TITLE.test(lines[sections[to].line - 1]) ? withBreak(body, at(from)) : body;
  };
  return [
    ...lines.slice(0, sections[first].start),
    ...place(first + 1, first),
    ...a.gap,
    ...place(first, first + 1),
    ...b.gap,
    ...lines.slice(sections[first + 1].end),
  ].join("\n");
}

/** Repeat section `index` right after itself. */
export function duplicateSection(source: string, index: number): string | null {
  const sections = findSections(source);
  if (!sections[index]) return null;
  const lines = source.split("\n");
  const { body, gap } = split(lines, sections[index]);
  // Space the copy the way the chart already spaces its sections.
  const spaced = sections.slice(0, -1).some((s) => split(lines, s).gap.some((l) => !l.trim()));
  return [
    ...lines.slice(0, sections[index].start),
    ...body,
    ...(spaced ? [""] : []),
    ...withoutBreak(body, sections[index].line - 1 - sections[index].start),
    ...gap,
    ...lines.slice(sections[index].end),
  ].join("\n");
}
