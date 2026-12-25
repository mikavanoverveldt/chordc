/**
 * Source-edit inserts for the §4 coverage matrix.
 *
 * Every item writes valid chart syntax at the caret.  This list mirrors
 * FRONTEND_MANUAL.md §4 and is checked by `scripts/check_feature_map.py`.
 */

export type FeatureInsert = {
  id: string;
  feature: string;
  label: string;
  text: string;
  description: string;
};

export type InsertGroup = {
  id: string;
  label: string;
  items: FeatureInsert[];
};

export const INSERT_GROUPS: InsertGroup[] = [
  {
    id: "structure",
    label: "Structure",
    items: [
      { id: "comment", feature: "D-03", label: "Comment", text: "# note\n", description: "Whole line ignored" },
      { id: "section", feature: "D-04", label: "Section", text: ": Verse\n", description: "Boxed section title" },
      { id: "section-delimited", feature: "D-05", label: "Delimited section", text: "= Chorus\n", description: "Section with double bars" },
      { id: "section-recall", feature: "D-05", label: "Reprint a section", text: "@Chorus\n", description: "Print an earlier section again; add +2 to modulate" },
      { id: "song-map", feature: "D-14", label: "Song map", text: "map: auto\n", description: "Running order under the header, set in the front matter" },
      { id: "page-break", feature: "D-06", label: "Page break", text: "+\n", description: "Start a new page" },
      { id: "page-break-section", feature: "D-07", label: "Page break + section", text: "+ Bridge\n", description: "Break followed by a delimited section" },
      { id: "repeat", feature: "C-06", label: "Repeat group", text: "( C G Am F ) x2\n", description: "Repeat with a count" },
      { id: "volta", feature: "C-07", label: "First/second ending", text: "1. C G 2. Am F\n", description: "Volta brackets" },
      { id: "span", feature: "C-27", label: "Bracket over bars", text: "!span\"solo\" C G Am F !endspan\n", description: "Labelled bracket from !span to !endspan" },
      { id: "spacer", feature: "D-09", label: "Vertical spacer", text: "-\n", description: "Deliberate blank line" },
    ],
  },
  {
    id: "text",
    label: "Text and floats",
    items: [
      { id: "text", feature: "D-10", label: "Text line", text: "- lyric line\n", description: "Annotation or lyric line" },
      { id: "chords-over-words", feature: "D-14", label: "Chords above words", text: "~ [C]words with [G]chords\n", description: "Each [chord] prints above its syllable" },
      { id: "literal", feature: "D-12", label: "Literal line", text: "; literal   spacing kept\n", description: "Spaces preserved" },
      { id: "columns-2", feature: "D-11", label: "Two columns", text: "- left  right\n", description: "Split on double spaces" },
      { id: "columns-3", feature: "D-11", label: "Three columns", text: "- left  centre  right\n", description: "Three-column text" },
      { id: "float-left", feature: "D-08", label: "Left float", text: "< intro\n", description: "Label attached to the next row" },
      { id: "float-right", feature: "D-08", label: "Right float", text: "> outro\n", description: "Right-aligned row label" },
      { id: "float-left-box", feature: "D-08", label: "Boxed left float", text: "<= intro\n", description: "Boxed left label" },
      { id: "float-right-box", feature: "D-08", label: "Boxed right float", text: ">= outro\n", description: "Boxed right label" },
      { id: "transpose-marker", feature: "D-13", label: "Transpose marker", text: "[D]", description: "Wrap a text or section token" },
      { id: "lyric-prefix", feature: "T-01", label: "Lyric prefix", text: "- ", description: "Start a lyric line at the caret" },
      { id: "literal-prefix", feature: "T-02", label: "Literal prefix", text: "; ", description: "Preserve spacing from the caret" },
      { id: "columns-prefix", feature: "T-03", label: "Column separator", text: "  ", description: "Two spaces split text columns" },
      { id: "marker-wrap", feature: "T-04", label: "Bracket marker", text: "[]", description: "Move the caret inside the brackets" },
    ],
  },
  {
    id: "bars",
    label: "Bars and rhythm",
    items: [
      { id: "split", feature: "C-02", label: "Split bar", text: "_", description: "Two chord changes in one bar" },
      { id: "alternate", feature: "C-27", label: "Alternate changes", text: "{Em7_A7} ", description: "Small reharmonisation above the bar before it" },
      { id: "indent", feature: "C-03", label: "Indent cell", text: "X ", description: "Indent the row" },
      { id: "blank", feature: "C-04", label: "Blank chord", text: "* ", description: "Invisible chord cell" },
      { id: "no-chord", feature: "C-05", label: "No chord", text: "NC ", description: "Visible no-chord marker" },
      { id: "double-bar", feature: "C-08", label: "Double bar", text: "|| ", description: "Double bar line" },
      { id: "simile", feature: "C-09", label: "Simile mark", text: "% ", description: "Repeat the previous bar" },
      { id: "simile-two", feature: "C-09", label: "Two-bar simile", text: "%% ", description: "Repeat two previous bars" },
      { id: "reprint", feature: "C-10", label: "Reprint 2 bars", text: "%2 ", description: "Expand the previous two bars" },
      { id: "meter", feature: "C-11", label: "Per-bar meter", text: "3:4 ", description: "Meter before the next bar" },
      { id: "rest-whole", feature: "C-12", label: "Whole rest", text: "r1 ", description: "Rest occupying a bar" },
      { id: "rest-half", feature: "C-12", label: "Half rest", text: "r2 ", description: "Half rest" },
      { id: "rest-quarter", feature: "C-12", label: "Quarter rest", text: "r4 ", description: "Quarter rest" },
      { id: "rest-multi", feature: "C-12", label: "Multi-bar rest", text: "R8 ", description: "Eight bars of rest in one cell" },
      { id: "crescendo", feature: "C-28", label: "Crescendo", text: "!< ", description: "Hairpin from the next chord to !end, a dynamic or the section end" },
      { id: "diminuendo", feature: "C-28", label: "Diminuendo", text: "!> ", description: "Closing hairpin from the next chord" },
      { id: "hairpin-end", feature: "C-28", label: "End hairpin", text: "!end ", description: "Stop the hairpin before the next chord" },
      { id: "diamond", feature: "C-13", label: "Diamond", text: " diamond", description: "Attach a diamond to the chord" },
      { id: "fermata", feature: "C-13", label: "Fermata", text: " fermata", description: "Attach a fermata to the chord" },
      { id: "accent", feature: "C-13", label: "Accent", text: " !accent", description: "Accent the chord before it" },
      { id: "marcato", feature: "C-13", label: "Marcato", text: " !marcato", description: "Strong accent on the chord before it" },
      { id: "stacc", feature: "C-13", label: "Staccato", text: " !stacc", description: "Play the chord before it short" },
      { id: "stop", feature: "C-13", label: "Stop", text: " !stop", description: "Stop after the chord before it" },
      { id: "choke", feature: "C-13", label: "Choke", text: " !choke", description: "Choke the chord before it" },
      { id: "dynamic", feature: "C-27", label: "Dynamic", text: "!mf ", description: "Also !pp !p !mp !f !ff !sfz, under the next chord" },
      { id: "cue-fill", feature: "C-13", label: "Fill cue", text: "!fill ", description: "Boxed FILL above the bar" },
      { id: "cue-build", feature: "C-13", label: "Build cue", text: "!build ", description: "Boxed BUILD above the bar" },
      { id: "cue-break", feature: "C-13", label: "Break cue", text: "!break ", description: "Boxed BREAK above the bar" },
      { id: "cue-hits", feature: "C-13", label: "Hits cue", text: "!hits ", description: "Boxed HITS above the bar" },
      { id: "cue-text", feature: "C-13", label: "Text cue", text: '!"drums out" ', description: "Your own boxed band cue" },
      { id: "push", feature: "C-14", label: "Push", text: "<", description: "Push the next chord" },
      { id: "push-double", feature: "C-14", label: "Sixteenth push", text: "<<", description: "Push immediately before a chord" },
      { id: "tie", feature: "C-15", label: "Tie", text: "^", description: "Tie after the chord" },
      { id: "stroke", feature: "C-15", label: "Stroke", text: ",", description: "Stroke after the chord" },
      { id: "stroke-two", feature: "C-15", label: "Two strokes", text: ",,", description: "Two strokes after the chord" },
      { id: "rhythm", feature: "C-27", label: "Rhythmic hits", text: ' !rhythm"4 8 8 2"', description: "Stemmed slashes for the chord's bar (r rest, ~ tie)" },
    ],
  },
  {
    id: "blocks",
    label: "Staff, colour and navigation",
    items: [
      { id: "tab", feature: "C-20", label: "TAB staff", text: "TAB\n", description: "Six-line TAB block" },
      { id: "tab-four", feature: "C-20", label: "TAB4 staff", text: "TAB4\n", description: "Four-line TAB block" },
      { id: "strum", feature: "C-20", label: "Strum pattern", text: "STRUM D - D U - U D U\n", description: "Stroke arrows with counts (x mute, > accent)" },
      { id: "ruler", feature: "C-20", label: "Ruler", text: "RULER\n", description: "Horizontal rule" },
      { id: "ruler-dashed", feature: "C-20", label: "Dashed ruler", text: "DASHED3\n", description: "Dashed rule, width 3" },
      { id: "colour", feature: "C-21", label: "Colour marker", text: "p1 ", description: "Colour the next chord" },
      { id: "colour-persistent", feature: "C-21", label: "Persistent colour", text: "P2 ", description: "Keep a colour active" },
      { id: "colour-reset", feature: "C-21", label: "Reset colour", text: "P0 ", description: "Return to the default ink" },
      { id: "diagram-row", feature: "C-22", label: "Diagram row", text: ".. ", description: "Diagrams above every chord" },
      { id: "diagram-chord", feature: "C-23", label: "One-chord diagram", text: ".", description: "Diagram dot after a chord" },
      { id: "diagram-def", feature: "C-24", label: "Diagram definition", text: "// C x32010\n", description: "Override a chord shape" },
      { id: "segno", feature: "C-26", label: "Segno", text: "$ ", description: "Segno sign" },
      { id: "coda-from", feature: "C-26", label: "Coda (from)", text: "o ", description: "Coda-from sign" },
      { id: "coda-to", feature: "C-26", label: "Coda (to)", text: "O ", description: "Coda-to sign" },
      { id: "fine", feature: "C-26", label: "Fine", text: "fine ", description: "Fine marking" },
      { id: "dc-coda", feature: "C-26", label: "D.C. al coda", text: "D.C. al coda ", description: "Navigation instruction" },
      { id: "ds-fine", feature: "C-26", label: "D.S. al fine", text: "D.S. al fine ", description: "Navigation instruction" },
      { id: "to-coda", feature: "C-26", label: "To Coda", text: "To Coda ", description: "Jump instruction" },
    ],
  },
];

export const INSERT_ITEMS: FeatureInsert[] = INSERT_GROUPS.flatMap(
  (group) => group.items,
);
