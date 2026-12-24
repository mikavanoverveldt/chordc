/** Move the caret's section past its neighbour, or duplicate it (Alt+Shift+arrows, Mod+Shift+D). */
import { isolateHistory } from "@codemirror/commands";
import { foldEffect, foldedRanges } from "@codemirror/language";
import type { EditorView } from "@codemirror/view";
import { frontMatterLineCount } from "../lib/frontmatter";
import { foldAt, isSectionLine } from "./folds";

/** `: Verse`, `= Verse`, `<= Verse`, `+ Verse`, `[Verse]`, `Verse:`. A bare `+` is not one. */
const TITLE_LINE = /^\s*(?:[biur]{0,4}[:=]|[<>][biur]{0,4}[:=]|\+(?!\s*\d)\s*\S)/;
const FLOAT_LINE = /^\s*[<>](?:\s|[biur]{0,4}[-=:])/;
/** Lines that belong to the title written under them: comments, floats, `[A]` key changes. */
const LEAD_LINE = /^\s*(?:#|[<>](?:\s|[biur]{0,4}-)|\[[A-H][#b]?(?:m|-)?\]\s*$)/;
/** Blank lines and bare page breaks stay where they are; the sections move between them. */
const SPACER_LINE = /^\s*\+?\s*$/;

type Section = {
  /** First line, comments and floats above the title included. */
  start: number;
  title: number;
  /** After the last line that travels with the section. */
  end: number;
  /** Start of the next section, or the line count. */
  next: number;
};

export function sections(lines: string[]): Section[] {
  const skip = frontMatterLineCount(lines.join("\n"));
  const titles: number[] = [];
  let block = false;
  let empty = false; // nothing but lead lines since the last title
  for (let i = skip; i < lines.length; i += 1) {
    const text = lines[i];
    if (block || text.trim().startsWith("<<<")) {
      block = !text.trim().startsWith(">>>");
      empty = false;
    } else if ((TITLE_LINE.test(text) || isSectionLine(text.trim())) && !(empty && FLOAT_LINE.test(text))) {
      titles.push(i);
      empty = true;
    } else if (!SPACER_LINE.test(text) && !LEAD_LINE.test(text)) {
      empty = false;
    }
  }
  const starts = titles.map((title, n) => {
    const floor = n ? titles[n - 1] + 1 : skip;
    let start = title;
    while (start > floor && LEAD_LINE.test(lines[start - 1])) start -= 1;
    return start;
  });
  return titles.map((title, n) => {
    const next = starts[n + 1] ?? lines.length;
    let end = next;
    while (end > title + 1 && SPACER_LINE.test(lines[end - 1])) end -= 1;
    return { start: starts[n], title, end, next };
  });
}

/** `+ Verse` is a page break and `= Verse`: the break keeps its place, the rest travels. */
function body(lines: string[], section: Section): { brk: string[]; text: string[] } {
  const text = lines.slice(section.start, section.end);
  const at = section.title - section.start;
  const page = /^\s*\+(?:\s*=)?(.*)$/.exec(text[at]);
  if (!page) return { brk: [], text };
  text[at] = `=${page[1]}`;
  return { brk: ["+"], text };
}

/** A title line as [before the name, name, after it]. */
function titleParts(line: string): [string, string, string] {
  const match =
    /^(\s*(?:\+\s*=?|[<>]?[biur]{0,4}[:=])\s*)(.*?)(\s*$|(?: {2}|\t).*$)/.exec(line) ??
    /^(\s*\[?\s*)(.*?)(\s*[\]:]\s*)$/.exec(line);
  return match ? [match[1], match[2], match[3]] : [line, "", ""];
}

/** "Verse 2 x2" is number 2 of "Verse", played twice. */
function numbered(name: string) {
  const [, plain, times = ""] = /^(.*?)(\s*[([]?\b(?:x\d+|\d+x)[)\]]?)?$/i.exec(name)!;
  const match = /^(.*\S)\s+(\d+)$/.exec(plain);
  return { base: match ? match[1] : plain, number: match ? Number(match[2]) : 1, times };
}

/** The title line with the next free number for its name. */
function renumbered(line: string, titles: string[]): string {
  const [before, name, after] = titleParts(line);
  if (!name) return line;
  const { base, times } = numbered(name);
  const taken = titles
    .map((title) => numbered(titleParts(title)[1]))
    .filter((other) => other.base.toLowerCase() === base.toLowerCase())
    .map((other) => other.number);
  return `${before}${base} ${Math.max(1, ...taken) + 1}${times}${after}`;
}

export type SectionEdit = {
  lines: string[];
  /** The line the caret goes to. */
  line: number;
  /** Old and new title line of every section that moved. */
  moved: [number, number][];
};

/** `step` -1 or 1 swaps with that neighbour, 0 duplicates; null when there is nothing to do. */
export function editSection(lines: string[], caret: number, step: -1 | 0 | 1): SectionEdit | null {
  const all = sections(lines);
  const at = all.findIndex((s) => caret >= s.start && caret < s.next);
  const here = all[at];
  const other = all[at + step];
  if (!here || !other) return null;
  const offset = Math.min(caret, here.end - 1) - here.start;

  if (step === 0) {
    const copy = body(lines, here).text;
    const title = here.title - here.start;
    copy[title] = renumbered(copy[title], all.map((s) => lines[s.title]));
    // Set the copy off with a blank line if this chart does that between sections.
    const spaced =
      all.length === 1 || all.slice(0, -1).some((s) => lines.slice(s.end, s.next).some((t) => !t.trim()));
    const gap = spaced ? [""] : [];
    return {
      lines: [...lines.slice(0, here.end), ...gap, ...copy, ...lines.slice(here.end)],
      line: here.end + gap.length + offset,
      moved: [],
    };
  }

  const [first, second] = step < 0 ? [other, here] : [here, other];
  const a = body(lines, first);
  const b = body(lines, second);
  const tail = (s: Section) => lines.slice(s.end, s.next);
  const out = [...lines.slice(0, first.start), ...a.brk];
  const secondAt = out.length;
  out.push(...b.text, ...tail(first), ...b.brk);
  const firstAt = out.length;
  out.push(...a.text, ...tail(second), ...lines.slice(second.next));
  return {
    lines: out,
    line: (step < 0 ? secondAt : firstAt) + offset,
    moved: [
      [first.title, firstAt + first.title - first.start],
      [second.title, secondAt + second.title - second.start],
    ],
  };
}

/** Editor command: one undo step, the caret and any folds travel with their section. */
export function sectionCommand(step: -1 | 0 | 1) {
  return (view: EditorView): boolean => {
    const { doc, selection } = view.state;
    const lines = doc.toString().split("\n");
    const head = doc.lineAt(selection.main.head);
    const edit = editSection(lines, head.number - 1, step);
    // Handled even when there is nowhere to go: the keys must not fall through to "copy line".
    if (!edit) return true;
    const next = edit.lines.join("\n");
    let from = 0;
    while (from < lines.length && lines[from] === edit.lines[from]) from += 1;
    let same = 0;
    while (
      same < Math.min(lines.length, edit.lines.length) - from &&
      lines[lines.length - 1 - same] === edit.lines[edit.lines.length - 1 - same]
    )
      same += 1;
    const lineStart = (all: string[], index: number) =>
      all.slice(0, index).reduce((sum, text) => sum + text.length + 1, 0);
    const start = Math.min(lineStart(lines, from), doc.length);
    const oldEnd = Math.max(start, doc.length - lines.slice(lines.length - same).join("\n").length);
    const insert = next.slice(start, next.length - (doc.length - oldEnd));
    const anchor =
      lineStart(edit.lines, edit.line) +
      Math.min(selection.main.head - head.from, edit.lines[edit.line].length);

    const folded = new Set<number>();
    const ranges = foldedRanges(view.state).iter();
    for (; ranges.value; ranges.next()) folded.add(doc.lineAt(ranges.from).number - 1);
    const refold = edit.moved.flatMap(([was, now]) => {
      const range = folded.has(was) ? foldAt(next, lineStart(edit.lines, now)) : null;
      return range ? [foldEffect.of(range)] : [];
    });

    view.dispatch({
      changes: { from: start, to: oldEnd, insert },
      selection: { anchor },
      effects: refold,
      annotations: isolateHistory.of("full"),
      userEvent: step ? "move.section" : "input.duplicate",
      scrollIntoView: true,
    });
    return true;
  };
}
