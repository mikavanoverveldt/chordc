/** Layout a chart can carry in its front matter, with the built-in values (see chart_layout.py). */
export const LAYOUT_DEFAULTS: Record<string, string | number> = {
  paper: "a4",
  orientation: "portrait",
  font_size: "M",
  bars_per_row: 4,
  align: "left",
  chord_font: "chordsheet-font",
  text_font: "PatrickHand",
  section_style: "regular",
};

export const LAYOUT_KEYS = Object.keys(LAYOUT_DEFAULTS);
