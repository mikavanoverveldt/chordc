/**
 * Text-only fold candidates for the chord sheet editor.
 *
 * Folding is derived from the source text (sections, page breaks and the
 * leading front-matter block), so it works before the compiler has answered
 * with token/kinds.  Offsets are document offsets, matching CodeMirror.
 */

export type FoldRange = { from: number; to: number };
export type FoldKind = "frontmatter" | "section" | "pagebreak";
export type FoldCandidate = FoldRange & { kind: FoldKind };

type LineSpan = { from: number; to: number; text: string };

const FRONT_MATTER_FENCE = /^---\s*$/;
const SECTION_LINE = /^:\s*\S/;
/** `[Chorus]` or `Verse 2:` from a pasted song; same names as `_SECTION_NAME` in parser.py. */
const SECTION_NAME =
  "(?:verse|chorus|pre[ -]?chorus|bridge|intro|outro|tag|interlude|solo|refrain|instrumental|ending)(?:\\s*\\d+)?";
const PASTED_SECTION = new RegExp(`^\\s*(?:\\[\\s*${SECTION_NAME}\\s*\\]|${SECTION_NAME}\\s*:)\\s*$`, "i");
const PAGE_BREAK_LINE = /^\+\s*$/;

function lines(source: string): LineSpan[] {
  const out: LineSpan[] = [];
  let start = 0;
  for (let index = 0; index <= source.length; index += 1) {
    if (index === source.length || source[index] === "\n") {
      let end = index;
      if (end > start && source[end - 1] === "\r") end -= 1;
      out.push({ from: start, to: end, text: source.slice(start, end) });
      start = index + 1;
    }
  }
  return out;
}

export function isSectionLine(text: string): boolean {
  return SECTION_LINE.test(text) || PASTED_SECTION.test(text);
}

export function isPageBreakLine(text: string): boolean {
  return PAGE_BREAK_LINE.test(text);
}

/** Fold inside the leading `---` block when it has at least one body line. */
export function frontMatterFold(source: string): FoldRange | null {
  const all = lines(source);
  if (all.length < 3 || !FRONT_MATTER_FENCE.test(all[0].text)) return null;
  for (let index = 1; index < all.length; index += 1) {
    if (!FRONT_MATTER_FENCE.test(all[index].text)) continue;
    if (index === 1) return null;
    const from = all[0].to;
    const to = all[index].from;
    return to > from ? { from, to } : null;
  }
  return null;
}

function extentOf(all: LineSpan[], startIndex: number): FoldRange | null {
  let next = startIndex + 1;
  while (next < all.length) {
    const text = all[next].text;
    if (isSectionLine(text) || isPageBreakLine(text) || text.trimStart().startsWith("@")) break;
    next += 1;
  }
  const from = all[startIndex].to;
  if (next === startIndex + 1) return null;
  const to = next < all.length ? all[next].from : all[all.length - 1].to;
  return to > from ? { from, to } : null;
}

/** One fold per section/page-break header, up to the next header or EOF. */
export function sectionFolds(source: string): FoldCandidate[] {
  const all = lines(source);
  const out: FoldCandidate[] = [];
  for (let index = 0; index < all.length; index += 1) {
    const text = all[index].text;
    const kind = isSectionLine(text)
      ? "section"
      : isPageBreakLine(text)
        ? "pagebreak"
        : null;
    if (!kind) continue;
    const range = extentOf(all, index);
    if (range) out.push({ ...range, kind });
  }
  return out;
}

/** Front matter first, then section folds. */
export function foldableRanges(source: string): FoldCandidate[] {
  const front = frontMatterFold(source);
  return [
    ...(front ? [{ ...front, kind: "frontmatter" as const }] : []),
    ...sectionFolds(source),
  ];
}

/**
 * The fold a gutter/service request at `pos` should toggle.  Front matter
 * folds only from its opening fence; sections fold from their header line.
 */
export function foldAt(source: string, pos: number): FoldRange | null {
  const all = lines(source);
  const index = all.findIndex((line) => pos >= line.from && pos <= line.to);
  if (index === -1) return null;
  if (index === 0) {
    const front = frontMatterFold(source);
    if (front) return front;
  }
  const text = all[index].text;
  if (!isSectionLine(text) && !isPageBreakLine(text)) return null;
  return extentOf(all, index);
}

/** Folds that fully contain a target position, for unfolding before a jump. */
export function foldsContaining(
  source: string,
  from: number,
  to: number,
): FoldRange[] {
  return foldableRanges(source).filter(
    (range) => range.from < to && range.to > from,
  );
}
