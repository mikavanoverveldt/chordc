/** F2 on a chord: rename every occurrence of exactly that chord on chord lines. */
import { StateEffect, StateField, type Extension } from "@codemirror/state";
import { Decoration, EditorView, keymap, showTooltip, type Tooltip } from "@codemirror/view";
import { isolateHistory } from "@codemirror/commands";
import { api } from "../api/client";
import type { TokenLine } from "../api/types";

export type ChordSpot = { from: number; to: number; name: string };

/** The chords on chord lines, as document ranges. A trailing `?` (optional chord) stays put. */
export function chordSpots(source: string, lines: TokenLine[]): ChordSpot[] {
  const texts = source.split("\n");
  const byLine = new Map(lines.map((line) => [line.line, line.tokens]));
  const spots: ChordSpot[] = [];
  let offset = 0;
  texts.forEach((text, index) => {
    // The server counts characters, the editor UTF-16 units.
    const characters = Array.from(text);
    for (const token of byLine.get(index + 1) ?? []) {
      if (token.type !== "chord") continue;
      const from = offset + characters.slice(0, token.start).join("").length;
      const name = characters.slice(token.start, token.end).join("").replace(/\?+$/, "");
      if (name) spots.push({ from, to: from + name.length, name });
    }
    offset += text.length + 1;
  });
  return spots;
}

/**
 * A caret, or a selection inside one chord (a double click), means that chord
 * everywhere. A wider selection limits the change to the chords inside it.
 */
export function renameScope(spots: ChordSpot[], from: number, to: number, head: number) {
  // Where two chords touch the caret, the one starting there wins.
  const at = (pos: number) =>
    spots.find((spot) => spot.from <= pos && pos < spot.to) ?? spots.find((spot) => spot.to === pos);
  const whole = spots.find((spot) => spot.from <= from && to <= spot.to);
  if (from === to || whole) {
    const target = from === to ? at(head) : whole;
    return { spots: target ? spots : [], initial: target?.name, selection: false };
  }
  const inside = spots.filter((spot) => spot.from >= from && spot.to <= to);
  return { spots: inside, initial: inside[0]?.name, selection: true };
}

/** True when `name` is read as one chord. */
async function isChord(name: string): Promise<boolean> {
  const { lines } = await api.tokens(name);
  return chordSpots(name, lines).some((spot) => spot.from === 0 && spot.name === name.replace(/\?+$/, ""));
}

type Open = { tooltip: Tooltip; marks: ChordSpot[] };
const setOpen = StateEffect.define<Open | null>();
const mark = Decoration.mark({ class: "cm-rename-match" });

const openField = StateField.define<Open | null>({
  create: () => null,
  update(value, transaction) {
    for (const effect of transaction.effects) if (effect.is(setOpen)) return effect.value;
    // Typing or moving the caret puts the field away.
    return transaction.docChanged || transaction.selection ? null : value;
  },
  provide: (field) => [
    showTooltip.from(field, (value) => value?.tooltip ?? null),
    EditorView.decorations.from(field, (value) =>
      value ? Decoration.set(value.marks.map((spot) => mark.range(spot.from, spot.to))) : Decoration.none,
    ),
  ],
});

function close(view: EditorView): boolean {
  if (!view.state.field(openField, false)) return false;
  view.dispatch({ effects: setOpen.of(null) });
  view.focus();
  return true;
}

function element<K extends keyof HTMLElementTagNameMap>(tag: K, props: object = {}): HTMLElementTagNameMap[K] {
  return Object.assign(document.createElement(tag), props);
}

function show(view: EditorView, scope: ReturnType<typeof renameScope>) {
  const { spots, initial, selection } = scope;
  const places = (name: string) => spots.filter((spot) => spot.name === name);
  const form = element("form", { className: "cm-rename-chord" });
  form.setAttribute("aria-label", "Rename chord");
  const note = element("p");
  note.setAttribute("role", "status");
  let input: HTMLInputElement | null = null;
  let old = initial ?? "";

  const marks = () => (initial ? places(old) : []);
  const describe = () => {
    const count = places(old).length;
    note.className = "";
    note.textContent = `${count} ${count === 1 ? "place" : "places"} in the ${selection ? "selection" : "chart"}`;
  };

  if (!initial) {
    note.textContent = selection ? "No chord in the selection." : "Put the cursor on a chord to rename it.";
    form.append(note);
  } else {
    const names = [...new Set(spots.map((spot) => spot.name))];
    const row = element("div");
    let which: HTMLElement;
    if (selection && names.length > 1) {
      const select = element("select");
      select.setAttribute("aria-label", "Chord to rename");
      for (const name of names) select.add(new Option(name, name));
      select.value = old;
      select.onchange = () => {
        old = select.value;
        input!.value = old;
        describe();
        // Same tooltip, so the field keeps its focus.
        view.dispatch({ effects: setOpen.of({ tooltip, marks: marks() }) });
      };
      which = select;
    } else {
      which = element("strong", { textContent: old });
    }
    input = element("input", { type: "text", value: old, spellcheck: false, autocomplete: "off" });
    input.setAttribute("aria-label", "New chord");
    // Phone keyboards must not rewrite chord names.
    input.setAttribute("autocapitalize", "off");
    input.setAttribute("autocorrect", "off");
    input.setAttribute("enterkeyhint", "done");
    row.append("Rename ", which, " to ", input, element("button", { type: "submit", className: "button primary small", textContent: "Rename" }));
    describe();
    form.append(row, note);
  }

  form.onsubmit = async (event) => {
    event.preventDefault();
    const next = input!.value.trim();
    if (!next || next === old) return void close(view);
    const doc = view.state.doc;
    let valid = false;
    let message = `“${next}” is not a chord.`;
    try {
      valid = await isChord(next);
    } catch {
      message = "Could not check the chord. Try again.";
    }
    // Closed or edited while waiting: nothing to apply.
    if (!form.isConnected || view.state.doc !== doc) return;
    if (!valid) {
      note.className = "text-error";
      note.textContent = message;
      input!.select();
      return;
    }
    const changes = places(old).map((spot) => ({
      from: spot.from,
      to: spot.to,
      // An optional `?` already follows this occurrence.
      insert: doc.sliceString(spot.to, spot.to + 1) === "?" ? next.replace(/\?+$/, "") : next,
    }));
    view.dispatch({
      changes,
      effects: [
        setOpen.of(null),
        EditorView.announce.of(`Renamed ${changes.length} ${old} to ${next}`),
      ],
      // Its own undo step, even right after typing.
      annotations: isolateHistory.of("full"),
      userEvent: "input.rename",
    });
    view.focus();
  };
  form.onkeydown = (event) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();
    close(view);
  };
  // The field keeps the browser's own menu (paste), not the source menu.
  form.oncontextmenu = (event) => event.stopPropagation();

  const tooltip: Tooltip = {
    pos: view.state.selection.main.head,
    above: true,
    create: () => ({ dom: form, mount: () => input?.select() }),
  };
  view.dispatch({ effects: setOpen.of({ tooltip, marks: marks() }) });
  input?.focus();
  input?.select();
}

export function openChordRename(view: EditorView): boolean {
  const { doc, selection } = view.state;
  const source = doc.toString();
  void api
    // The server also breaks lines at these, which would shift every later line.
    .tokens(source.replace(/[\v\f\x85\u2028\u2029]/g, " "))
    .then(({ lines }) => {
      // The chart, caret or tab moved on while the chords were being read.
      if (!view.dom.isConnected || view.state.doc !== doc || view.state.selection !== selection) return;
      const { from, to, head } = selection.main;
      show(view, renameScope(chordSpots(source, lines), from, to, head));
    })
    .catch(() => {
      if (view.dom.isConnected) view.dispatch({ effects: EditorView.announce.of("Could not read the chords") });
    });
  return true;
}

export const chordRename: Extension = [
  openField,
  keymap.of([
    { key: "F2", run: openChordRename, preventDefault: true },
    { key: "Escape", run: close },
  ]),
];
