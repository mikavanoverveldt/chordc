/**
 * Conservative source formatter: trim trailing spaces and tidy blank lines.
 * Front matter and `<<<` … `>>>` free-text blocks are kept verbatim, and every
 * other line keeps its indentation and internal spacing.
 */
import { isolateHistory } from "@codemirror/commands";
import type { StateCommand } from "@codemirror/state";
import { parseFrontMatter } from "../lib/frontmatter";

type Line = { text: string; eol: string };

function splitLines(source: string): Line[] {
  const lines: Line[] = [];
  let start = 0;
  for (let index = 0; index < source.length; index += 1) {
    if (source[index] !== "\n") continue;
    const crlf = index > start && source[index - 1] === "\r";
    lines.push({
      text: source.slice(start, crlf ? index - 1 : index),
      eol: crlf ? "\r\n" : "\n",
    });
    start = index + 1;
  }
  if (start < source.length) lines.push({ text: source.slice(start), eol: "" });
  return lines;
}

export function formatSource(source: string): string {
  const lines = splitLines(source);
  if (!lines.length) return "";

  const frontMatter = parseFrontMatter(source);
  const verbatim = lines.map(() => false);
  if (frontMatter.present) {
    for (let index = frontMatter.start; index <= frontMatter.end; index += 1) {
      verbatim[index] = true;
    }
  }

  // Free-text blocks keep their lines byte for byte, from `<<<` through `>>>`.
  let inBlock = false;
  for (let index = 0; index < lines.length; index += 1) {
    if (frontMatter.present && index <= frontMatter.end) continue;
    const trimmed = lines[index].text.replace(/^[ \t]+/, "");
    if (inBlock) {
      verbatim[index] = true;
      if (trimmed.startsWith(">>>")) inBlock = false;
    } else if (!trimmed.startsWith("#") && trimmed.startsWith("<<<")) {
      verbatim[index] = true;
      inBlock = true;
    }
  }

  const out: { text: string; eol: string; verbatim: boolean }[] = [];
  for (const [index, line] of lines.entries()) {
    if (verbatim[index]) {
      out.push({ ...line, verbatim: true });
      continue;
    }
    const text = line.text.replace(/[ \t]+$/, "");
    if (text) {
      out.push({ text, eol: line.eol, verbatim: false });
      continue;
    }
    // Drop leading and repeated blank lines; trailing ones are trimmed below.
    if (!out.length || out[out.length - 1].text === "") continue;
    out.push({ text: "", eol: line.eol, verbatim: false });
  }
  while (out.length && !out[out.length - 1].verbatim && !out[out.length - 1].text) out.pop();
  if (!out.length) return "";

  const newline = lines.some((line) => line.eol === "\r\n") ? "\r\n" : "\n";
  if (!out[out.length - 1].eol) out[out.length - 1].eol = newline;
  return out.map((line) => line.text + line.eol).join("");
}

export const formatSourceCommand: StateCommand = ({ state, dispatch }) => {
  const source = state.doc.toString();
  const next = formatSource(source);
  if (next === source) return false;
  dispatch(
    state.update(
      { changes: { from: 0, to: state.doc.length, insert: next } },
      { annotations: isolateHistory.of("full") },
    ),
  );
  return true;
};
