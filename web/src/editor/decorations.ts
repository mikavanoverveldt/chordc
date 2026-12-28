import type { Diagnostic, TokenLine, Vocabulary } from "../api/types";
import { tagCompletions } from "../lib/tags";

export type MarkRange = {
  from: number;
  to: number;
  type: string;
};

/** Convert server token offsets (per line) into document offsets. */
export function tokenRanges(
  lines: TokenLine[],
  lineTexts: string[],
): MarkRange[] {
  const ranges: MarkRange[] = [];
  let offset = 0;
  const byLine = new Map<number, TokenLine>();
  for (const line of lines) byLine.set(line.line, line);
  for (let index = 0; index < lineTexts.length; index += 1) {
    const line = byLine.get(index + 1);
    const length = lineTexts[index].length;
    if (line) {
      for (const token of line.tokens) {
        const from = offset + Math.max(0, Math.min(length, token.start));
        const to = offset + Math.max(0, Math.min(length, token.end));
        if (to > from) ranges.push({ from, to, type: token.type });
      }
    }
    offset += length + 1;
  }
  return ranges;
}

export type WhitespaceRange = {
  from: number;
  to: number;
  kind: "tab" | "column-gap";
};

/**
 * Mark tabs everywhere and runs of two or more spaces on annotation lines.
 * A double space is the column separator, so making it visible prevents
 * accidental column splits.  Literal (`;`) lines keep their spaces.
 */
export function whitespaceRanges(
  lineText: string,
  lineOffset: number,
  isTextLine: boolean,
): WhitespaceRange[] {
  const out: WhitespaceRange[] = [];
  if (!isTextLine) {
    for (let i = 0; i < lineText.length; i += 1) {
      if (lineText[i] === "\t") out.push({ from: lineOffset + i, to: lineOffset + i + 1, kind: "tab" });
    }
    return out;
  }
  const literal = lineText.trimStart().startsWith(";");
  for (let i = 0; i < lineText.length; i += 1) {
    if (lineText[i] === "\t") {
      out.push({ from: lineOffset + i, to: lineOffset + i + 1, kind: "tab" });
    }
  }
  if (literal) return out;
  const re = / {2,}/g;
  let match: RegExpExecArray | null;
  while ((match = re.exec(lineText))) {
    out.push({ from: lineOffset + match.index, to: lineOffset + match.index + match[0].length, kind: "column-gap" });
  }
  return out;
}

export type DiagnosticRange = MarkRange & {
  severity: "warning" | "error";
  message: string;
};

export function diagnosticRanges(
  diagnostics: Diagnostic[],
  lineTexts: string[],
): DiagnosticRange[] {
  const starts: number[] = [];
  let offset = 0;
  for (const text of lineTexts) {
    starts.push(offset);
    offset += text.length + 1;
  }
  const out: DiagnosticRange[] = [];
  for (const diagnostic of diagnostics) {
    if (diagnostic.line <= 0 || diagnostic.line > lineTexts.length) continue;
    const text = lineTexts[diagnostic.line - 1];
    const start = Math.max(0, Math.min(text.length, diagnostic.column - 1));
    let length = 1;
    const quoted = /'([^']*)'/.exec(diagnostic.message);
    if (quoted && text.slice(start, start + quoted[1].length) === quoted[1]) {
      length = Math.max(1, quoted[1].length);
    } else {
      const rest = text.slice(start);
      const word = /^\S+/.exec(rest);
      length = word ? word[0].length : Math.max(1, text.length - start);
    }
    out.push({
      from: starts[diagnostic.line - 1] + start,
      to: starts[diagnostic.line - 1] + start + length,
      type: "diagnostic",
      severity: diagnostic.severity,
      message: diagnostic.message,
    });
  }
  return out;
}

/** True when the cursor is inside a leading `---` front-matter block. */
export function insideFrontMatter(textBeforeCursor: string): boolean {
  const fences = textBeforeCursor.match(/^---\s*$/gm);
  return Boolean(fences && fences.length % 2 === 1);
}

export type CompletionOption = {
  label: string;
  type: string;
  detail?: string;
  apply?: string;
  boost?: number;
};

export function completionOptions(
  vocabulary: Vocabulary | null,
  inFrontMatter: boolean,
  line = "",
): CompletionOption[] {
  const tags = inFrontMatter ? tagCompletions(line) : null;
  if (tags) return tags.map((label) => ({ label, type: "text", detail: "tag" }));
  if (!vocabulary) return [];
  if (inFrontMatter) {
    return vocabulary.frontMatterKeys.map((key) => ({
      label: key,
      type: "keyword",
      detail: "front matter",
      apply: `${key}: `,
    }));
  }
  const options: CompletionOption[] = [];
  for (const root of vocabulary.roots) {
    for (const quality of vocabulary.qualities) {
      options.push({ label: root + quality, type: "constant", detail: "chord" });
    }
  }
  for (const word of vocabulary.navigation) {
    options.push({ label: word, type: "keyword", detail: "navigation" });
  }
  for (const word of vocabulary.directives) {
    options.push({ label: word, type: "keyword", detail: "directive" });
  }
  // After ``: ``, ``= ``, ``+ `` or ``@`` the marker is there: offer the bare name.
  const marked = /^\s*(?:(?:[biur]{1,4})?(?::\s+|=\s*)|[<>][biur]{0,4}[-=:]\s+|\+\s*=?\s*|@\s*)[\w#./-]*$/i.test(line);
  for (const word of vocabulary.sectionWords) {
    const text = marked ? word : `: ${word}`;
    options.push({ label: text, type: "text", detail: "section", apply: text });
  }
  return options;
}
