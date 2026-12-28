/**
 * Source formatter for chord charts.
 *
 * Tidy blank lines and spacing the way the demo sheets are written: one blank
 * line between sections, comments and the body, no loose blank lines inside a
 * section, and chord rows with single spaces between chords. Glued chords
 * (``CG``) are split using the server's chord tokens. Front matter and
 * `<<<` … `>>>` free-text blocks are kept verbatim.
 */
import { isolateHistory } from "@codemirror/commands";
import type { StateCommand } from "@codemirror/state";
import type { TokenLine } from "../api/types";
import { parseFrontMatter } from "../lib/frontmatter";

type Line = { text: string; eol: string };
type Emitted = { text: string; eol: string };
type Kind = "content" | "heading" | "comment" | "frontmatter";
type ChordSpan = { start: number; end: number };
type Tok = { text: string; comment?: boolean };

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

/** Chord spans from the editor's syntax tokens, keyed by 1-based line number. */
function chordSpansByLine(tokenLines: TokenLine[]): Map<number, ChordSpan[]> {
  const map = new Map<number, ChordSpan[]>();
  for (const entry of tokenLines) {
    const spans: ChordSpan[] = [];
    for (const token of entry.tokens) {
      if (token.type !== "chord" || token.end <= token.start) continue;
      const last = spans[spans.length - 1];
      if (last && last.start === token.start && last.end === token.end) continue;
      spans.push({ start: token.start, end: token.end });
    }
    spans.sort((a, b) => a.start - b.start || a.end - b.end);
    map.set(entry.line, spans);
  }
  return map;
}

/** Insert a space between two chords that were typed with no space between. */
function separateChords(line: string, spans: ChordSpan[] | undefined): string {
  if (!spans || spans.length < 2) return line;
  const cuts: number[] = [];
  for (let index = 1; index < spans.length; index += 1) {
    const previous = spans[index - 1];
    const current = spans[index];
    if (current.start === previous.end && current.start > previous.start) {
      cuts.push(current.start);
    }
  }
  let out = line;
  for (const cut of cuts.reverse()) {
    out = `${out.slice(0, cut)} ${out.slice(cut)}`;
  }
  return out;
}

function splitLeadingXs(text: string): string {
  const match = /^(X+)(.*)$/.exec(text);
  if (!match) return text;
  const [, run, rest] = match;
  if (run.length === 1 && !rest) return text;
  const tail = rest.replace(/^[ \t]+/, "");
  return `${run.split("").join(" ")}${tail ? ` ${tail}` : ""}`;
}

function formatBrace(text: string): string {
  const closed = text.endsWith("}");
  const inner = text.slice(1, closed ? -1 : undefined).trim();
  const tidy = inner.replace(/[ \t]+/g, " ").replace(/[ \t]*_[ \t]*/g, "_");
  return `{${tidy}${closed ? "}" : ""}`;
}

/** Split a chord row on whitespace while keeping quotes, braces and comments whole. */
function chordTokens(line: string): Tok[] {
  const tokens: Tok[] = [];
  let current = "";
  let index = 0;
  const flush = () => {
    if (current) {
      tokens.push({ text: current });
      current = "";
    }
  };
  while (index < line.length) {
    const char = line[index];
    if (char === " " || char === "\t") {
      flush();
      index += 1;
      continue;
    }
    if (char === '"') {
      current += char;
      index += 1;
      while (index < line.length) {
        current += line[index];
        if (line[index] === '"') {
          index += 1;
          break;
        }
        index += 1;
      }
      continue;
    }
    if (char === "{") {
      flush();
      let token = "{";
      index += 1;
      while (index < line.length) {
        token += line[index];
        if (line[index] === "}") {
          index += 1;
          break;
        }
        index += 1;
      }
      tokens.push({ text: formatBrace(token) });
      continue;
    }
    if (char === "#") {
      if (current) {
        current += char;
        index += 1;
        continue;
      }
      const rest = line.slice(index);
      const hex = /^#[0-9a-fA-F]{3,8}(?![0-9a-fA-F])/.exec(rest);
      const previous = tokens[tokens.length - 1]?.text ?? "";
      if (hex && /^[Pp][1-9]$/.test(previous)) {
        current += hex[0];
        index += hex[0].length;
        continue;
      }
      tokens.push({ text: rest.replace(/[ \t]+$/, ""), comment: true });
      break;
    }
    if (char === "_") {
      flush();
      tokens.push({ text: "_" });
      index += 1;
      continue;
    }
    if (char === ":" && line[index + 1] === "|") {
      flush();
      tokens.push({ text: ":|" });
      index += 2;
      continue;
    }
    if (char === "|") {
      flush();
      let end = index + 1;
      while (end < line.length && line[end] === "|") end += 1;
      if (line[end] === ":") end += 1;
      tokens.push({ text: line.slice(index, end) });
      index = end;
      continue;
    }
    current += char;
    index += 1;
  }
  flush();
  return tokens;
}

/** Put spaces around repeat-group parentheses and repeat counts, not chord suffixes. */
function expandToken(text: string): string[] {
  const out: string[] = [];
  let token = text;
  while (token.startsWith("(") && token.length > 1) {
    out.push("(");
    token = token.slice(1);
  }
  if (token === "(") {
    out.push(token);
    return out;
  }
  let repeat = "";
  const repeatMatch = /^(.*?)(\)+)(x\d+|\d+x)$/i.exec(token);
  if (repeatMatch) {
    token = repeatMatch[1] + repeatMatch[2];
    repeat = repeatMatch[3];
  }
  let opens = 0;
  let closes = 0;
  for (const char of token) {
    if (char === "(") opens += 1;
    else if (char === ")") closes += 1;
  }
  let trailing = Math.max(0, closes - opens);
  const trailingCloses: string[] = [];
  while (trailing > 0 && token.endsWith(")")) {
    token = token.slice(0, -1);
    trailingCloses.push(")");
    trailing -= 1;
  }
  if (token) out.push(token);
  out.push(...trailingCloses);
  if (repeat) out.push(repeat);
  return out;
}

function formatChordLine(raw: string, spans: ChordSpan[] | undefined): string {
  const trimmed = raw.replace(/[ \t]+$/, "");
  const separated = separateChords(trimmed, spans);
  const indent = /^[ \t]*/.exec(separated)![0];
  let body = separated.slice(indent.length).trim();
  if (!body) return "";
  body = splitLeadingXs(body);
  const out: Tok[] = [];
  for (const token of chordTokens(body)) {
    if (token.comment) out.push(token);
    else for (const part of expandToken(token.text)) out.push({ text: part });
  }
  return indent + out.map((token) => token.text).join(" ");
}

/** Put one space after a text, section, page-break, lyric or literal marker. */
function tidyPrefix(raw: string): string {
  const match = /^([ \t]*)(.*)$/.exec(raw)!;
  const indent = match[1];
  const body = match[2];
  const style = /^([biur]{1,4})(?=[-=:;])/.exec(body);
  const prefix = style ? style[1] : "";
  let rest = body.slice(prefix.length);
  if (/^[-=:;~+]/.test(rest)) {
    if (!(rest.startsWith("+") && /^\+\s*\d/.test(rest))) {
      const marker = rest[0];
      const after = rest.slice(1);
      if (after && !/^[ \t]/.test(after)) rest = `${marker} ${after}`;
    }
  }
  return indent + prefix + rest;
}

const SECTION_WORD =
  "(?:verse|pre[- ]?chorus|chorus|bridge|intro|outro|tag|interlude|solo|refrain|instrumental|ending)";
const PASTED_HEADING = new RegExp(
  `^(?:\\[\\s*${SECTION_WORD}\\s*\\d*\\s*\\]|${SECTION_WORD}\\s*\\d*\\s*:)$`,
  "i",
);

function isHeading(trimmed: string): boolean {
  if (/^[biur]{0,4}[:=]/.test(trimmed)) return true;
  if (trimmed.startsWith("+") && !/^\+\s*\d/.test(trimmed)) return true;
  return PASTED_HEADING.test(trimmed);
}

function looksLikeChordLine(
  trimmed: string,
  tokens: TokenLine["tokens"] | undefined,
): boolean {
  if (/^#/.test(trimmed)) return false;
  if (/^(?:[biur]{1,4})?[-=:;~+]/.test(trimmed)) return false;
  if (/^[<>](?:[biur]{0,4}[-=:]|\s|$)/.test(trimmed)) return false;
  if (trimmed.startsWith("@") || trimmed.startsWith("//")) return false;
  if (/^STRUM(?:\s|$)/i.test(trimmed)) return false;
  if (isHeading(trimmed)) return false;
  if (tokens?.length) {
    const types = new Set(tokens.map((token) => token.type));
    if (types.has("text") || types.has("literal") || types.has("section")) return false;
  }
  return true;
}

export function formatSource(source: string, tokenLines: TokenLine[] = []): string {
  const lines = splitLines(source);
  if (!lines.length) return "";

  const frontMatter = parseFrontMatter(source);
  const verbatim = lines.map(() => false);
  if (frontMatter.present) {
    for (let index = frontMatter.start; index <= frontMatter.end; index += 1) {
      verbatim[index] = true;
    }
  }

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

  const newline = lines.some((line) => line.eol === "\r\n") ? "\r\n" : "\n";
  const spans = chordSpansByLine(tokenLines);
  const tokensByLine = new Map(tokenLines.map((entry) => [entry.line, entry.tokens]));
  const out: Emitted[] = [];
  let previous: Kind | null = null;
  let hadBlank = false;

  const pushBlank = () => {
    if (out.length && out[out.length - 1].text !== "") {
      out.push({ text: "", eol: newline });
    }
  };

  if (frontMatter.present) {
    for (let index = 0; index < frontMatter.start; index += 1) {
      const text = lines[index].text.replace(/[ \t]+$/, "");
      if (!text.trim()) continue;
      out.push({ text, eol: lines[index].eol || newline });
    }
    for (let index = frontMatter.start; index <= frontMatter.end; index += 1) {
      out.push({ ...lines[index] });
    }
    previous = "frontmatter";
  }

  const bodyStart = frontMatter.present ? frontMatter.end + 1 : 0;
  for (let index = bodyStart; index < lines.length; index += 1) {
    const line = lines[index];
    if (verbatim[index]) {
      const start = index === bodyStart || !verbatim[index - 1];
      if (start) {
        if (previous === "frontmatter") pushBlank();
        previous = "content";
        hadBlank = false;
      }
      out.push({ ...line });
      continue;
    }

    const raw = line.text.replace(/[ \t]+$/, "");
    if (!raw.trim()) {
      hadBlank = true;
      continue;
    }

    const trimmed = raw.trim();
    const lineTokens = tokensByLine.get(index + 1);
    const chordLine = looksLikeChordLine(trimmed, lineTokens);
    const text = chordLine
      ? formatChordLine(raw, spans.get(index + 1))
      : looksLikeComment(trimmed)
        ? raw
        : tidyPrefix(raw);
    const kind: Kind = looksLikeComment(trimmed)
      ? "comment"
      : isHeading(trimmed)
        ? "heading"
        : "content";

    let needBlank = false;
    if (out.length) {
      if (previous === "frontmatter") needBlank = true;
      else if (kind === "heading") {
        needBlank = previous !== "heading" && !(previous === "comment" && !hadBlank);
      } else if (kind === "comment") {
        needBlank = previous === "content";
      }
    }
    if (needBlank) pushBlank();
    out.push({ text, eol: line.eol });
    previous = kind;
    hadBlank = false;
  }

  if (!out.length) return "";
  if (!out[out.length - 1].eol) out[out.length - 1].eol = newline;
  return out.map((line) => line.text + line.eol).join("");
}

function looksLikeComment(trimmed: string): boolean {
  return trimmed.startsWith("#");
}

export function formatSourceCommand(tokenLines: TokenLine[] = []): StateCommand {
  return ({ state, dispatch }) => {
    const source = state.doc.toString();
    const next = formatSource(source, tokenLines);
    if (next === source) return false;
    dispatch(
      state.update(
        { changes: { from: 0, to: state.doc.length, insert: next } },
        { annotations: isolateHistory.of("full") },
      ),
    );
    return true;
  };
}
