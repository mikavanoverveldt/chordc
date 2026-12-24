import type { OptionValues } from "../api/types";

/** Render options where omitting the key means "inherit front matter/config". */
export const INHERIT_OPTIONS: ReadonlySet<string> = new Set([
  "key",
  "source_key",
  "title",
  "artist",
  "kicker",
  "url",
  "lyrics",
  "date",
  "spelling",
  "part",
  "show_diagrams",
]);

/**
 * Build the flat options object sent to `/api/compile`.
 *
 * `undefined`/`null` means inherit, so the key is omitted; an empty value for
 * an inheritable option is also omitted. Unknown keys pass through.
 */
export function sanitizeOptions(overrides: OptionValues): OptionValues {
  const out: OptionValues = {};
  for (const [name, raw] of Object.entries(overrides)) {
    if (raw === undefined || raw === null) continue;
    if (raw === "" && INHERIT_OPTIONS.has(name)) continue;
    out[name] = raw;
  }
  return out;
}

/** The exact JSON body a compile request carries. */
export function compileRequestBody(source: string, options: OptionValues) {
  return { source, options: sanitizeOptions(options) };
}
