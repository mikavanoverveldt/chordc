/**
 * Source edits for repeats: identical chord rows become `( … ) xN`, a repeat
 * is written out again, and `(` over a selection wraps it (SPEC 1.1).
 */
import { frontMatterLineCount } from "./frontmatter";

export type RepeatEdit = { from: number; to: number; insert: string };

/**
 * One chord-row token; anything else (text, titles, markers, groups) is left alone. After the root
 * only chord qualities and capital roots follow, so lyrics like ``come home`` or ``coda`` never match.
 */
const CHORD =
  /^(?:\.\.?|diamond|fermata|<>|\^|\d+:\d+|[pP]\d|[<[_]*(?:[A-Ha-h*,%X/]|N\.?C|r\d)(?:maj|ma|min|mi|dim|aug|sus|add|alt|omit|no|r\d|[A-HXbmMjo0-9#♯♭*,_.^[\]|<>%/?'+\-°øΔ△]|\([^()\s]*\))*)$/;
const NOT_A_CHORD = /^(?:fine|d\.?[cs]\.?|al)$/i;
const HEADING =
  /^(?:\[\s*[A-H][#b]?(?:m|-)?\s*\]|\[?\s*(?:verse|chorus|pre[ -]?chorus|bridge|intro|outro|tag|interlude|solo|refrain|instrumental|ending)(?:\s*\d+)?\s*(?:\]|:))$/i;
const PREFIXED = /^\s*(?:[biur]{0,4}[-;:=]|[#+>]|\/\/|<(?:$|[\s=:-]|[biur]+[-=:]))/;
const ENDING = /(^|[\s(])\+?\d+(\.-\d+)?\./;
/** Signs that must stay single: writing a repeat out would double them. */
const SIGN = /(^|[\s(])(segno|coda|fine|d\.?[cs]\.)(?![a-z])/i;
/** ``%2`` counts written bars, so adding or removing copies before it changes what it plays. */
const REPRINT = /%\d/;
const SECTION = /^\s*(?:\+|[biur]{0,4}[:=])/;
const COUNT = /^\s*(?:(\d+)\s*x|x\s*(\d+))/i;

function isChordRow(line: string): boolean {
  const text = line.trim();
  if (text === "X" || PREFIXED.test(text) || HEADING.test(text)) return false;
  if ((text.split('"').length - 1) % 2 || text.split("[").length !== text.split("]").length) return false;
  const words = text.replace(/"[^"]*"/g, " ").split(/\s+/).filter(Boolean);
  return words.length > 0 && words.every((word) => CHORD.test(word) && !NOT_A_CHORD.test(word));
}

type Line = { text: string; from: number; chart: boolean };

/** Every source line; `chart` is false inside front matter and `<<<` blocks. */
function chartLines(source: string): Line[] {
  const skip = frontMatterLineCount(source);
  let from = 0;
  let block = false;
  return source.split("\n").map((text, index) => {
    const line = { text, from, chart: index >= skip };
    from += text.length + 1;
    if (line.chart && (block || text.trim().startsWith("<<<"))) {
      line.chart = false;
      block = !text.includes(">>>");
    }
    return line;
  });
}

/** First and last line touched; a selection ending at a line start leaves that line out. */
function touched(source: string, from: number, to: number): [number, number] {
  const lineOf = (at: number) => source.slice(0, at).split("\n").length - 1;
  return [lineOf(from), lineOf(to > from && source[to - 1] === "\n" ? to - 1 : to)];
}

/** Collapse every run of identical rows, or row groups, among the selected lines. */
export function makeRepeat(source: string, from: number, to: number): RepeatEdit | null {
  if (from === to || REPRINT.test(source)) return null;
  const lines = chartLines(source);
  const [first, last] = touched(source, from, to);
  // Runs of chord rows; blank lines do not separate rows, anything else does. Rows inside
  // a repeat or after a 1./2. ending stay as they are.
  const groups = repeatGroups(source);
  const runs: { at: number; key: string; text: string }[][] = [[]];
  let ending = false;
  for (let at = 0; at <= last; at += 1) {
    const { text, chart } = lines[at];
    if (chart && !text.trim()) continue;
    if (chart && (SECTION.test(text) || HEADING.test(text.trim()))) ending = false;
    else if (chart && groups.some((g) => g.lines[1] === at)) ending = ENDING.test(text.slice(text.lastIndexOf(")") + 1));
    else if (chart && !PREFIXED.test(text) && ENDING.test(text)) ending = true;
    if (at < first) continue;
    const free = chart && !ending && !groups.some((g) => g.lines[0] <= at && at <= g.lines[1]);
    if (free && isChordRow(text)) {
      runs[runs.length - 1].push({ at, text: text.trim(), key: text.trim().replace(/\s+/g, " ") });
    } else runs.push([]);
  }
  const found: { start: number; end: number; text: string }[] = [];
  for (const rows of runs) {
    for (let i = 0; i < rows.length; ) {
      let size = 0;
      let times = 0;
      // The group that covers the most rows wins; the shortest one on a tie.
      for (let p = 1; p * 2 <= rows.length - i; p += 1) {
        let n = 1;
        while (i + (n + 1) * p <= rows.length
          && rows.slice(i, i + p).every((row, j) => row.key === rows[i + n * p + j].key)) n += 1;
        if (n > 1 && n * p > size * times) [size, times] = [p, n];
      }
      if (!size) {
        i += 1;
        continue;
      }
      const head = lines[rows[i].at].text;
      const indent = head.slice(0, head.length - head.trimStart().length);
      const body = rows.slice(i, i + size).map((row) => row.text).join(`\n${indent}  `);
      found.push({ start: rows[i].at, end: rows[i + size * times - 1].at, text: `${indent}( ${body} ) x${times}` });
      i += size * times;
    }
  }
  if (!found.length) return null;
  const start = found[0].start;
  const end = found[found.length - 1].end;
  const out = lines.slice(start, end + 1).map((line) => line.text);
  for (const group of [...found].reverse()) {
    out.splice(group.start - start, group.end - group.start + 1, group.text);
  }
  return { from: lines[start].from, to: lines[end].from + lines[end].text.length, insert: out.join("\n") };
}

/** A `(` … `)` pair as source offsets: `from`/`to` include the parentheses and count. */
type Group = { from: number; bodyFrom: number; bodyTo: number; to: number; times: number; lines: [number, number] };

function repeatGroups(source: string): Group[] {
  const open: { from: number; bodyFrom: number; line: number }[] = [];
  const groups: Group[] = [];
  const blank = (match: string) => "~".repeat(match.length);
  chartLines(source).forEach(({ text, from, chart }, line) => {
    if (!chart || /^\s*#/.test(text)) return;
    // Outside a group only chord lines can open one.
    if (!open.length) {
      if (PREFIXED.test(text)) return;
      const prose = text.replace(/"[^"]*"/g, " ").match(/(?<![^\s(])[a-z']{2,}(?![^\s)])/gi) ?? [];
      if (prose.filter((word) => !CHORD.test(word)).length > 1) return;
    }
    const code = text
      .replace(/"[^"]*"?/g, blank)
      .replace(/(^|\s)#(?![0-9a-fA-F]{3}).*/, blank)
      .replace(/(?<=[^\s(])\([^()\s]*\)/g, blank) // ``C(add9)`` is part of the chord
      .replace(/\|:/g, "( ")
      .replace(/:\|/g, " )");
    for (let i = 0; i < code.length; i += 1) {
      if (code[i] === "(") {
        open.push({ from: from + i, bodyFrom: from + i + (text[i] === "|" ? 2 : 1), line });
      } else if (code[i] === ")") {
        const start = open.pop();
        if (!start) continue;
        const count = COUNT.exec(text.slice(i + 1));
        groups.push({
          from: start.from,
          bodyFrom: start.bodyFrom,
          bodyTo: from + i - (text[i - 1] === ":" ? 1 : 0),
          to: from + i + 1 + (count?.[0].length ?? 0),
          times: count ? Number(count[1] ?? count[2]) : 2,
          lines: [start.line, line],
        });
      }
    }
  });
  return groups;
}

/**
 * Write out the repeats at the cursor (the innermost one) or in the selection.
 * shortcut: groups with 1./2. endings or navigation signs are left alone; spread them over the copies if asked.
 */
export function unrollRepeat(source: string, from: number, to: number): RepeatEdit | null {
  if (REPRINT.test(source)) return null;
  const [first, last] = touched(source, from, to);
  const usable = repeatGroups(source).filter((g) => {
    const body = source.slice(g.bodyFrom, g.bodyTo);
    return g.lines[0] <= last && g.lines[1] >= first && g.times >= 1 && g.times <= 32
      && !ENDING.test(body) && !SIGN.test(body)
      // A comment on the last row would swallow whatever follows the written-out copies.
      && !/(^|\s)#(?![0-9a-fA-F]{3}).*\n\s*$/.test(body);
  });
  const contains = (a: Group, b: Group) => a !== b && a.from <= b.from && a.to >= b.to;
  const around = from === to ? usable.filter((g) => g.from <= from && from <= g.to) : [];
  // Groups are listed in closing order, so the first one around the cursor is the innermost.
  const targets = around.length
    ? [around[0]]
    : usable.filter((g) => !usable.some((other) => contains(other, g))).sort((a, b) => a.from - b.from);
  if (!targets.length) return null;
  const start = targets[0].from;
  const end = targets[targets.length - 1].to;
  let insert = source.slice(start, end);
  for (const g of [...targets].reverse()) {
    const before = source.slice(source.lastIndexOf("\n", g.from - 1) + 1, g.from);
    const after = source.slice(g.to).split("\n", 1)[0];
    const indent = /^\s*/.exec(before)![0];
    const body = source.slice(g.bodyFrom, g.bodyTo).split("\n").map((row) => row.trim()).filter(Boolean);
    const ownRows = body.length > 1 || (!before.trim() && /^\s*(#.*)?$/.test(after));
    const written = Array<string>(g.times).fill(body.join(`\n${indent}`)).join(ownRows ? `\n${indent}` : " ");
    insert = insert.slice(0, g.from - start) + written + insert.slice(g.to - start);
  }
  return { from: start, to: end, insert };
}

/** `(` typed over a selection: wrap it, spaced as a repeat where it stands alone on a chord line. */
export function wrapSelection(
  source: string,
  from: number,
  to: number,
): (RepeatEdit & { anchor: number; head: number }) | null {
  const selected = source.slice(from, to);
  // A closing paren after a comment would be commented out.
  const core = selected.replace(/\s#(?![0-9a-fA-F]{3}).*$/, "").trim();
  if (!core) return null;
  const start = from + selected.indexOf(core);
  const end = start + core.length;
  const line = source.slice(source.lastIndexOf("\n", start - 1) + 1).split("\n", 1)[0];
  const alone = /^\s?$/.test(source.charAt(start - 1)) && /^\s?$/.test(source.charAt(end));
  const pad = alone && !PREFIXED.test(line) ? " " : "";
  const anchor = start + 1 + pad.length;
  return { from: start, to: end, insert: `(${pad}${core}${pad})`, anchor, head: anchor + core.length };
}
