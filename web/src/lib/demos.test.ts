import { DEMOS } from "./demos";
import { INSERT_ITEMS } from "./featureInserts";
import { parseFrontMatter } from "./frontmatter";

/** How an item looks anywhere in a chart, where its insert text carries sample arguments. */
const SHAPES: Record<string, RegExp> = {
  comment: /^# (?!chordc:)/m,
  section: /^: \S/m,
  "section-delimited": /^= \S/m,
  "section-recall": /^@\S/m,
  "song-map": /^map:/m,
  "page-break": /^\+$/m,
  "page-break-section": /^\+ \S/m,
  repeat: /\( [^)\n]*\) x\d/,
  volta: /(^|\s)1\.(-\d\.)? .* \d\. /m,
  span: /!span".*!endspan/,
  spacer: /^-$/m,
  text: /^- \S/m,
  "chords-over-words": /^~ .*\[\S+\]/m,
  literal: /^; /m,
  "columns-2": /^- .*\S {2,}\S/m,
  "columns-3": /^- .*\S {2,}\S.*\S {2,}\S/m,
  "float-left": /^< \S/m,
  "float-right": /^> \S/m,
  "float-left-box": /^<= \S/m,
  "float-right-box": /^>= \S/m,
  "transpose-marker": /^[-:=~] .*\[[A-H][#b]?\]/m,
  "lyric-prefix": /^- \S/m,
  "literal-prefix": /^; /m,
  "columns-prefix": /^- .*\S {2,}\S/m,
  "marker-wrap": /^[-:=~] .*\[[^\]\n]+\]/m,
};

/** The same for music, matched only outside comments, text lines and front matter. */
const MUSIC: Record<string, RegExp> = {
  split: /[A-G][^\s_]*_[A-G]/,
  alternate: /\{[^}\s]+_[^}\s]+\}/,
  meter: /(^|\s)\d+:\d+\s/m,
  "rest-half": /(^|[\s_])r2\.?(?=[\s_]|$)/m,
  "rest-quarter": /(^|[\s_])r4\.?(?=[\s_]|$)/m,
  "rest-multi": /(^|\s)R\d+(?=\s|$)/m,
  dynamic: /(^|\s)!(pp|p|mp|mf|f|ff|sfz)(?=\s|$)/m,
  "cue-break": /(^|\s)!break(?=[\s"]|$)/m,
  "cue-text": /!"[^"]+"/,
  push: /(^|\s)<[A-G]/m,
  "push-double": /<<[A-G]/,
  tie: /[^\s^]\^/,
  stroke: /[^\s,],(?!,)(?=\s|$)/m,
  "stroke-two": /[^\s,],,(?!,)/,
  rhythm: /!rhythm"[^"]+"/,
  strum: /^STRUM /m,
  "ruler-dashed": /^DASHED\d/m,
  colour: /(^|\s)p[1-9] /m,
  "colour-persistent": /(^|\s)P[1-9] /m,
  "diagram-chord": /(^|\s)[A-G][^\s.]*\.(?=\s|$)/m,
  "diagram-def": /^\/{2,} .*[x\d]{4}/m,
  fine: /(?<!al )\bfine\b/,
};

const music = (source: string) =>
  source
    .slice(parseFrontMatter(source).bodyStart)
    .split("\n")
    .filter((line) => !/^([#;~]|-(\s|$))/.test(line))
    .join("\n");

const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

it("offers at most five demo sheets, each with a title and a kicker", () => {
  expect(DEMOS.length).toBeGreaterThan(0);
  expect(DEMOS.length).toBeLessThanOrEqual(5);
  for (const demo of DEMOS) expect(demo.title && demo.kicker).toBeTruthy();
});

it("demonstrates every notation the editor can insert", () => {
  const missing = INSERT_ITEMS.filter(({ id, text }) => {
    if (SHAPES[id]) return !DEMOS.some((demo) => SHAPES[id].test(demo.source));
    // By default the inserted token itself, standing alone.
    const wanted = MUSIC[id] ?? new RegExp(`(^|\\s)${escape(text.trim())}(?=\\s|$)`, "m");
    return !DEMOS.some((demo) => wanted.test(music(demo.source)));
  });
  expect(missing.map((item) => item.id)).toEqual([]);
});
