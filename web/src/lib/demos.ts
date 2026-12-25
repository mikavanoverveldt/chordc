/** The demo sheets in examples/demo, bundled into the app; they are never written to a library. */
import { parseFrontMatter } from "./frontmatter";

const files = import.meta.glob<string>("../../../examples/demo/*.txt", {
  query: "?raw",
  import: "default",
  eager: true,
});

export const DEMOS = Object.keys(files).sort().map((file) => {
  const source = files[file].replace(/\r\n/g, "\n");
  const { fields } = parseFrontMatter(source);
  // The options a chart documents in a comment, as scripts/corpus_options.py reads them.
  const options = /^\s*#\s*chordc:\s*(\{.*\})\s*$/im.exec(source)?.[1];
  return {
    title: fields.title,
    kicker: fields.kicker,
    source,
    options: JSON.parse(options ?? "{}") as Record<string, unknown>,
  };
});

export type Demo = (typeof DEMOS)[number];
