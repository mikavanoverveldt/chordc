/**
 * Front-matter helpers for the editor form.
 *
 * Only the small YAML subset documented for chord sheets is understood:
 * a leading `---` fence, `key: value` lines and a closing `---` fence.
 * Everything the form does not explicitly change is preserved byte for byte:
 * comments, unknown and duplicate keys, quoting, inline comments, trailing
 * spaces and CRLF line endings.
 */

export type FrontMatter = {
  present: boolean;
  fields: Record<string, string>;
  /** Line index of the opening fence, or -1. */
  start: number;
  /** Line index of the closing fence, or -1. */
  end: number;
  /** Character offset of the first body character after the closing fence. */
  bodyStart: number;
};

export type FrontMatterValues = Record<string, string>;

const KEY_RE = /^(\s*)([A-Za-z_][\w-]*)(\s*:\s*)(.*)$/;

function bare(line: string): string {
  return line.endsWith("\r") ? line.slice(0, -1) : line;
}

function carriageReturn(line: string): string {
  return line.endsWith("\r") ? "\r" : "";
}

/** Split a raw YAML value into its scalar and a trailing inline comment. */
function splitValue(raw: string): { value: string; comment: string } {
  let quote: string | null = null;
  for (let index = 0; index < raw.length; index += 1) {
    const char = raw[index];
    if (quote) {
      if (char === "\\" && quote === '"') index += 1;
      else if (char === quote) quote = null;
    } else if (char === '"' || char === "'") {
      quote = char;
    } else if (char === "#" && (index === 0 || /\s/.test(raw[index - 1]))) {
      const commentStart = index > 0 && /\s/.test(raw[index - 1]) ? index - 1 : index;
      return { value: raw.slice(0, commentStart).trim(), comment: raw.slice(commentStart) };
    }
  }
  return { value: raw.trim(), comment: "" };
}

function unquote(value: string): string {
  if (value.length < 2) return value;
  const quote = value[0];
  if ((quote !== '"' && quote !== "'") || value[value.length - 1] !== quote) return value;
  const inner = value.slice(1, -1);
  return quote === '"' ? inner.replace(/\\"/g, '"') : inner.replace(/''/g, "'");
}

function displayValue(raw: string): string {
  return unquote(splitValue(raw).value).trim();
}

function hasUnsafePlainStart(value: string): boolean {
  return /^[#&*!|>@`"'[\]{}]/.test(value);
}

/**
 * Format a value for the YAML subset.  Quoted values keep their quote style;
 * values that would start a comment or another YAML construct are quoted.
 */
function formatValue(value: string, previousRaw: string): string {
  const previous = splitValue(previousRaw).value;
  const quote = previous[0];
  if ((quote === '"' || quote === "'") && previous.length > 1 && previous.endsWith(quote)) {
    const escaped = quote === '"' ? value.replace(/"/g, '\\"') : value.replace(/'/g, "''");
    return `${quote}${escaped}${quote}`;
  }
  if (hasUnsafePlainStart(value) || value.includes(" #")) {
    return `"${value.replace(/"/g, '\\"')}"`;
  }
  return value;
}

function separator(current: string): string {
  return current.endsWith(" ") ? current : `${current} `;
}

export function parseFrontMatter(source: string): FrontMatter {
  const lines = source.split("\n");
  let start = 0;
  // Blank and "#" comment lines may precede the fence, as in the compiler.
  while (start < lines.length && /^\s*(#|$)/.test(bare(lines[start]))) start += 1;
  if (start >= lines.length || bare(lines[start]).trim() !== "---") {
    return { present: false, fields: {}, start: -1, end: -1, bodyStart: 0 };
  }
  let end = -1;
  for (let index = start + 1; index < lines.length; index += 1) {
    if (bare(lines[index]).trim() === "---") {
      end = index;
      break;
    }
  }
  if (end < 0) return { present: false, fields: {}, start: -1, end: -1, bodyStart: 0 };

  const fields: Record<string, string> = {};
  for (let index = start + 1; index < end; index += 1) {
    const match = KEY_RE.exec(bare(lines[index]));
    // The compiler ignores the case of keys ("Paper:"), so the editor does too.
    const key = match?.[2].toLowerCase();
    if (match && key && !(key in fields)) fields[key] = displayValue(match[4]);
  }
  let bodyStart = 0;
  for (let index = 0; index <= end; index += 1) bodyStart += lines[index].length + 1;
  return { present: true, fields, start, end, bodyStart };
}

/** The sheet's effective note reading: German B is B flat, H is B. */
export const readsGerman = (effective: { options: Record<string, { value: unknown } | undefined> } | null | undefined) =>
  effective?.options.note_reading?.value === "german";

/** `[A]` alone on a line changes the key for the rows below it. */
export const KEY_CHANGE = /^\s*\[\s*([A-H][#b]?(?:m|-)?)\s*\]\s*$/;

/** The fields as the compiler reads them: comment lines may precede the block, and `Key:` counts. */
export function chartFields(source: string): Record<string, string> {
  const { fields } = parseFrontMatter(source.replace(/^(?:[ \t]*(?:#.*)?\r?\n)+/, ""));
  return Object.fromEntries(Object.entries(fields).map(([name, value]) => [name.toLowerCase(), value]));
}

/** Number of leading lines (fences included) taken by the front matter block. */
export function frontMatterLineCount(source: string): number {
  const parsed = parseFrontMatter(source);
  return parsed.present ? parsed.end + 1 : 0;
}

function stripLeadingBlankLine(source: string): string {
  if (source.startsWith("\r\n")) return source.slice(2);
  if (source.startsWith("\n")) return source.slice(1);
  return source;
}

/**
 * Apply only the supplied fields.  An empty value removes every occurrence of
 * that key; a non-empty value updates the first occurrence (or inserts a line
 * before the closing fence).  Untouched lines are returned unchanged.
 */
export function applyFrontMatter(source: string, updates: FrontMatterValues): string {
  const entries = Object.entries(updates).map(
    ([key, value]) => [key, value.replace(/[\r\n]+/g, " ").trim()] as const,
  );
  if (entries.length === 0) return source;

  const parsed = parseFrontMatter(source);
  const cr = source.includes("\r\n") ? "\r" : "";
  const lines = source.split("\n");

  if (!parsed.present) {
    const block = entries
      .filter(([, value]) => value !== "")
      .map(([key, value]) => `${key}: ${formatValue(value, "")}`);
    if (block.length === 0) return source;
    const eol = cr ? "\r\n" : "\n";
    return ["---", ...block, "---", "", stripLeadingBlankLine(source)].join(eol);
  }

  for (const [key, value] of entries) {
    if (value !== "") continue;
    let current = parseFrontMatter(lines.join("\n"));
    for (let index = current.end - 1; index > current.start; index -= 1) {
      const match = KEY_RE.exec(bare(lines[index]));
      if (match && match[2].toLowerCase() === key) {
        lines.splice(index, 1);
        current = parseFrontMatter(lines.join("\n"));
      }
    }
  }

  for (const [key, value] of entries) {
    if (value === "") continue;
    const current = parseFrontMatter(lines.join("\n"));
    let found = false;
    for (let index = current.start + 1; index < current.end; index += 1) {
      const match = KEY_RE.exec(bare(lines[index]));
      if (!match || match[2].toLowerCase() !== key) continue;
      found = true;
      if (displayValue(match[4]) !== value) {
        const { comment } = splitValue(match[4]);
        lines[index] =
          `${match[1]}${match[2]}${separator(match[3])}` +
          `${formatValue(value, match[4])}${comment}${carriageReturn(lines[index])}`;
      }
      break;
    }
    if (!found) {
      const opening = parseFrontMatter(lines.join("\n"));
      lines.splice(opening.end, 0, `${key}: ${formatValue(value, "")}${cr}`);
    }
  }

  return lines.join("\n");
}

/** Backwards-compatible name used by older callers. */
export const setFrontMatter = applyFrontMatter;

export const FRONT_MATTER_FIELDS = [
  { key: "title", label: "Title", type: "text" },
  { key: "artist", label: "Artist", type: "text" },
  { key: "kicker", label: "Kicker", type: "text", placeholder: "Small line above the title" },
  { key: "key", label: "Key", type: "text", placeholder: "C, Bb, F#m" },
  { key: "capo", label: "Capo", type: "number", min: 0, max: 24 },
  { key: "start", label: "Starting note", type: "text", placeholder: "E4" },
  { key: "tempo", label: "Tempo", type: "text", placeholder: "120" },
  { key: "time", label: "Time", type: "text", placeholder: "4/4" },
  { key: "feel", label: "Feel", type: "text", placeholder: "Shuffle" },
  { key: "duration", label: "Duration", type: "text", placeholder: "3:45" },
  { key: "map", label: "Song map", type: "text", placeholder: "auto, or I V C V C" },
  { key: "url", label: "URL", type: "text" },
  { key: "date", label: "Date", type: "text", placeholder: "YYYY-MM-DD" },
  { key: "copyright", label: "Copyright", type: "text", placeholder: "2024 Name" },
  { key: "ccli", label: "CCLI song number", type: "text" },
] as const;

export type FrontMatterField = (typeof FRONT_MATTER_FIELDS)[number];
