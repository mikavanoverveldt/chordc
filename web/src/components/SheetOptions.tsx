import { useEffect, useRef, useState, type InputHTMLAttributes } from "react";
import { useEditor } from "../app/store";
import { LAYOUT_DEFAULTS, LAYOUT_KEYS } from "../lib/chartLayout";
import { isTouch } from "../lib/touch";
import { applyFrontMatter, FRONT_MATTER_FIELDS, parseFrontMatter, type FrontMatterField } from "../lib/frontmatter";
import { doneOnEnter, NumberField, Segmented, SettingsWindow, Switch, type SettingsRow, type SettingsSection } from "./SettingsWindow";

type Choice = [value: string, label: string];

const textFonts: Choice[] = [["PatrickHand", "Patrick Hand"], ["BonaNova", "Serif"], ["Inter", "Sans serif"]];
const chordFonts: Choice[] = [["chordsheet-font", "Chord sheet"], ...textFonts];
const instruments: Choice[] = [["guitar", "Guitar"], ["ukulele", "Ukulele"], ["mandolin", "Mandolin"], ["dadgad", "DADGAD guitar"],
  ["bass", "Bass (4 strings)"], ["bass5", "Bass (5 strings)"], ["none", "None"]];
/** One control for reading and writing German note names. */
const NOTE_KEYS = ["note_reading", "note_writing"];
const NNS_KEYS = ["nns", "nns_numerals"];
/** Rows that stand for several options: a reset clears them all, hidden ones too. */
const ROW_KEYS: Record<string, string[]> = { german_notes: NOTE_KEYS, nns: NNS_KEYS };

/** What the on-screen keyboard should offer for a field. */
function keyboardHints(name: string): InputHTMLAttributes<HTMLInputElement> {
  if (!isTouch()) return {};
  const done = { enterKeyHint: "done" as const };
  if (name === "title" || name === "artist") return { ...done, autoCapitalize: "words" };
  if (name === "key" || name === "source_key") return { ...done, autoCorrect: "off", spellCheck: false };
  if (name === "tempo" || name === "capo") return { ...done, inputMode: "numeric" };
  return done;
}

/**
 * Typing edits a local draft; the source is rewritten after a short pause or
 * on blur. Writing on every keystroke recompiled the chart per key and trimmed
 * a trailing space before the next word could be typed.
 */
function MetadataInput({ field, value, onCommit }: {
  field: FrontMatterField; value: string; onCommit: (text: string) => void;
}) {
  const [draft, setDraft] = useState(value);
  const [focused, setFocused] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const pending = useRef<string | null>(null);
  const commit = useRef(onCommit);
  commit.current = onCommit;
  useEffect(() => { if (!focused) setDraft(value); }, [value, focused]);
  // Closing the window must not drop a pending edit.
  useEffect(() => () => {
    window.clearTimeout(timer.current);
    if (pending.current !== null) commit.current(pending.current);
  }, []);
  const flush = (text: string) => {
    window.clearTimeout(timer.current);
    pending.current = null;
    commit.current(text);
  };
  return <input {...keyboardHints(field.key)} aria-label={field.label} type={field.type} value={draft}
    placeholder={"placeholder" in field ? field.placeholder : undefined}
    min={"min" in field ? field.min : undefined} max={"max" in field ? field.max : undefined}
    onFocus={() => setFocused(true)}
    onBlur={e => { setFocused(false); if (e.target.validity.valid) flush(e.target.value); }}
    onKeyDown={e => {
      if (e.key === "Enter" && e.currentTarget.validity.valid) flush(e.currentTarget.value);
      doneOnEnter(e);
    }}
    onChange={e => {
      const text = e.target.value;
      setDraft(text);
      window.clearTimeout(timer.current);
      pending.current = e.target.validity.valid ? text : null;
      if (pending.current !== null) timer.current = window.setTimeout(() => flush(text), 400);
    }} />;
}

export function SheetOptions({ open, onClose }: { open: boolean; onClose: () => void }) {
  const editor = useEditor();
  const tab = editor.activeTab;
  if (!tab) return null;
  const metadata = parseFrontMatter(tab.source);
  const inChart = (name: string) => name in LAYOUT_DEFAULTS && Boolean(metadata.fields[name]);
  const value = (name: string, fallback: unknown) => {
    const effective = editor.effective?.options[name];
    if (!(name in LAYOUT_DEFAULTS)) return editor.options[name] ?? effective?.value ?? fallback;
    // The source is ahead of the last compile, so read the chart's own layout from it.
    const inherited = effective?.provenance === "front_matter" ? undefined : effective?.value;
    return editor.compileOptions[name] ?? (metadata.fields[name] || inherited) ?? fallback;
  };
  const writeChart = (updates: Record<string, string>, message: string) => {
    const source = editor.editorRef.current?.getValue() ?? tab.source;
    const updated = applyFrontMatter(source, updates);
    if (updated !== source) editor.applySource(updated, message);
  };
  /** A layout value the chart already carries is edited there, so it stays the same everywhere. */
  const set = (name: string, next: unknown) => {
    if (!inChart(name)) { editor.setOption(name, next); return; }
    writeChart({ [name]: String(next) }, "Layout updated in chart");
    if (editor.options[name] !== undefined) editor.resetOption(name);
  };
  const saveLayout = () => {
    writeChart(Object.fromEntries(Object.entries(LAYOUT_DEFAULTS).map(([name, fallback]) => [name, String(value(name, fallback))])),
      "Layout saved in chart");
    editor.resetChartOverrides(LAYOUT_KEYS);
  };
  const removeLayout = () => writeChart(Object.fromEntries(LAYOUT_KEYS.map(name => [name, ""])), "Layout removed from chart");
  const text = (name: string, fallback: unknown) => String(value(name, fallback));
  const chosen = (name: string, choices: Choice[], fallback: string) => {
    const current = text(name, fallback).toLowerCase();
    return choices.find(([choice]) => choice.toLowerCase() === current)?.[0] ?? text(name, fallback);
  };

  const row = (name: string, label: string, group: string | undefined, control: SettingsRow["control"]): SettingsRow => ({
    id: name, label, group, control,
    hint: inChart(name) && editor.options[name] === undefined ? "Saved in chart" : undefined,
    changed: editor.options[name] !== undefined,
    onReset: () => editor.resetOption(name),
  });
  const select = (name: string, label: string, choices: Choice[], fallback: string, group?: string) =>
    row(name, label, group, <select aria-label={label} value={chosen(name, choices, fallback)} onChange={e => set(name, e.target.value)}>
      {choices.map(([choice, shown]) => <option key={choice} value={choice}>{shown}</option>)}
    </select>);
  const segmented = (name: string, label: string, choices: Choice[], fallback: string, group?: string) =>
    row(name, label, group, <Segmented label={label} choices={choices} value={chosen(name, choices, fallback)}
      onChange={choice => set(name, choice)} />);
  const number = (name: string, label: string, fallback: number, min: number, max: number, group?: string) =>
    row(name, label, group, <NumberField stepper label={label} min={min} max={max} value={Number(value(name, fallback)) || fallback}
      onCommit={next => set(name, next)} />);
  const chordInput = (name: string, label: string, group?: string) =>
    row(name, label, group, <input {...keyboardHints(name)} onKeyDown={doneOnEnter} aria-label={label} value={text(name, "")}
      onChange={e => editor.setOption(name, e.target.value)} />);
  const colour = (name: string, label: string, fallback: string, group?: string) =>
    row(name, label, group, <span className="settings-inline">
      <input aria-label={label} type="color" value={text(name, fallback)} onChange={e => editor.setOption(name, e.target.value)} />
      <code>{text(name, fallback)}</code>
    </span>);
  const germanNotes = (): SettingsRow => {
    const read = text("note_reading", "international");
    const write = text("note_writing", "international");
    return {
      id: "german_notes", label: "German notes (H and B)",
      // A config file can set only one of the two: then neither choice is selected.
      hint: read === write ? "A written B then means B flat"
        : "Your config file sets only reading or writing. On sets both: a written B then means B flat",
      control: <Segmented label="German notes (H and B)" choices={[["international", "Off"], ["german", "On"]]}
        value={read === write ? read : ""} onChange={choice => editor.setOptions(Object.fromEntries(NOTE_KEYS.map(name => [name, choice])))} />,
      changed: NOTE_KEYS.some(name => editor.options[name] !== undefined),
      onReset: () => editor.resetChartOverrides(NOTE_KEYS),
    };
  };
  const meta = (key: FrontMatterField["key"], group: string): SettingsRow => {
    const field = FRONT_MATTER_FIELDS.find(item => item.key === key)!;
    return {
      id: field.key, label: field.label, group,
      control: <MetadataInput field={field} value={metadata.fields[field.key] ?? ""}
        onCommit={next => writeChart({ [field.key]: next }, "Metadata updated")} />,
    };
  };

  const sections: SettingsSection[] = [
    { id: "essentials", label: "Essentials", rows: [
      meta("title", "Song"), meta("artist", "Song"), meta("key", "Song"),
      meta("capo", "Song"), meta("start", "Song"), meta("tempo", "Song"), meta("time", "Song"), meta("feel", "Song"),
      meta("duration", "Song"), meta("map", "Song"),
      row("info_line", "Info line", "Song",
        <Switch label="Info line" checked={Boolean(value("info_line", false))} onChange={checked => editor.setOption("info_line", checked)} />),
      number("transpose", "Transpose (semitones)", 0, -48, 48, "Fit"),
      number("bars_per_row", "Bars per row", 4, 1, 16, "Fit"),
      select("bar_numbers", "Bar numbers", [["off", "Off"], ["row", "Continuous"], ["section", "Per section"]], "off", "Fit"),
      segmented("font_size", "Chord font size", [["XS", "XS"], ["S", "S"], ["M", "M"], ["L", "L"], ["XL", "XL"]], "M", "Fit"),
      { id: "chart_layout", label: "Layout in chart", group: "Fit",
        hint: "Paper, size and fonts travel with the chart",
        control: LAYOUT_KEYS.every(inChart)
          ? <button type="button" className="button" onClick={removeLayout}>Remove from chart</button>
          : <button type="button" className="button" onClick={saveLayout}>Save in chart</button> },
      row("keep_sections", "Keep sections together", "Fit",
        <Switch label="Keep sections together" checked={Boolean(value("keep_sections", false))} onChange={checked => editor.setOption("keep_sections", checked)} />),
      row("fill_page", "Fill the page", "Fit",
        <Switch label="Fill the page" checked={Boolean(value("fill_page", false))} onChange={checked => editor.setOption("fill_page", checked)} />),
    ] },
    { id: "page", label: "Page", rows: [
      select("paper", "Paper size", [["a4", "A4"], ["letter", "Letter"], ["legal", "Legal"]], "a4", "Paper"),
      segmented("orientation", "Orientation", [["portrait", "Portrait"], ["landscape", "Landscape"]], "portrait", "Paper"),
      segmented("align", "Alignment", [["left", "Left"], ["center", "Center"], ["right", "Right"]], "left", "Paper"),
      row("turn_cues", "Page turn cues", "Paper",
        <Switch label="Page turn cues" checked={Boolean(value("turn_cues", false))} onChange={checked => editor.setOption("turn_cues", checked)} />),
      colour("canvas_color", "Canvas color", "#ffffff", "Colour"),
      colour("font_color", "Ink color", "#000000", "Colour"),
      row("rehearsal_letters", "Rehearsal letters", "Sections",
        <Switch label="Rehearsal letters" checked={Boolean(value("rehearsal_letters", false))} onChange={checked => editor.setOption("rehearsal_letters", checked)} />),
      meta("url", "Credits"), meta("date", "Credits"),
      meta("copyright", "Credits"), meta("ccli", "Credits"),
      row("show_copyright", "Always print copyright", "Credits",
        <Switch label="Always print copyright" checked={Boolean(value("show_copyright", false))} onChange={checked => editor.setOption("show_copyright", checked)} />),
    ] },
    { id: "transpose", label: "Transpose", rows: [
      chordInput("key", "Target key"),
      chordInput("source_key", "Source key"),
      segmented("spelling", "Spelling", [["auto", "Auto"], ["sharps", "Sharps"], ["flats", "Flats"]], "auto"),
      row("capo_shapes", "Capo shapes", undefined,
        <Switch label="Capo shapes" checked={Boolean(value("capo_shapes", false))} onChange={checked => editor.setOption("capo_shapes", checked)} />),
    ] },
    { id: "notation", label: "Chord notation", rows: [
      segmented("simplify", "Simplify chords", [["", "Off"], ["triads", "Triads"], ["sevenths", "Sevenths"]], ""),
      segmented("maj7_style", "Major 7th", [["maj", "Cmaj7"], ["j", "Cj7"], ["M", "CM7"], ["triangle", "C△7"]], "maj"),
      segmented("minor_style", "Minor", [["m", "Am"], ["dash", "A−"], ["mi", "Ami"], ["min", "Amin"]], "m"),
      segmented("dim_style", "Diminished", [["dim", "Bdim"], ["circle", "B°"]], "dim"),
      segmented("hdim_style", "Half-diminished", [["m7b5", "Bm7♭5"], ["circle", "Bø7"]], "m7b5"),
      row("chord_legend", "Chords in this song", undefined,
        <Switch label="Chords in this song" checked={Boolean(value("chord_legend", false))} onChange={checked => editor.setOption("chord_legend", checked)} />),
      select("diagram_dict", "Diagram instrument", instruments, "guitar"),
      row("color_chords", "Color per chord", undefined,
        <Switch label="Color per chord" checked={Boolean(value("color_chords", false))} onChange={checked => editor.setOption("color_chords", checked)} />),
      { ...row("nns", "Nashville numbers", undefined,
        <Switch label="Nashville numbers" checked={Boolean(value("nns", false))} onChange={checked => editor.setOption("nns", checked)} />),
        onReset: () => editor.resetChartOverrides(NNS_KEYS) },
      ...(value("nns", false) ? [segmented("nns_numerals", "Number style", [["arabic", "1 4 5"], ["roman", "I IV V"]], "arabic")] : []),
      germanNotes(),
    ] },
    { id: "fonts", label: "Fonts", rows: [
      select("chord_font", "Chords", chordFonts, "chordsheet-font"),
      select("text_font", "Other text", textFonts, "PatrickHand"),
    ] },
  ];

  const preview = editor.compileStatus === "error" || editor.compileStatus === "stale" ? "Preview failed to update"
    : editor.compileStatus === "compiling" || editor.outOfDate ? "Updating preview…" : "Preview up to date";

  return <SettingsWindow open={open} docked title="Sheet options"
    subtitle={<span title={tab.name}>{metadata.fields.title || tab.name}</span>}
    sections={sections} onClose={onClose} testId="sheet-options" footerNote={preview}
    onResetSection={id => editor.resetChartOverrides(sections.find(section => section.id === id)!.rows
      .filter(item => item.onReset && item.changed).flatMap(item => ROW_KEYS[item.id] ?? [item.id]))} />;
}
