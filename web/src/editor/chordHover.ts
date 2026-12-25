/**
 * The card for a chord in the source: notes, degree in the key, diagram.
 * Mouse: hover. Keyboard: Alt-I at the cursor (Esc closes). Touch: select the chord.
 */
import { StateEffect, StateField, type Extension } from "@codemirror/state";
import {
  EditorView,
  ViewPlugin,
  closeHoverTooltips,
  hasHoverTooltips,
  hoverTooltip,
  keymap,
  showTooltip,
  type Tooltip,
  type ViewUpdate,
} from "@codemirror/view";
import { api } from "../api/client";
import type { ChordCard, OptionValues } from "../api/types";
import { isTouch } from "../lib/touch";
import { OPEN_OVERLAY } from "../viewer/viewOptions";

function cardDom(card: Extract<ChordCard, { ok: true }>): HTMLElement {
  const make = (tag: string, className: string, text = "") => {
    const element = document.createElement(tag);
    element.className = className;
    element.textContent = text;
    return element;
  };
  const dom = make("div", "cm-chord-card");
  dom.setAttribute("role", "status");
  const head = dom.appendChild(make("p", "cm-chord-head"));
  head.append(make("strong", "", card.name));
  head.append(
    make(
      "span",
      "muted",
      card.degree
        ? `${card.degree.roman} in ${card.degree.key}`
        : "Set key: to see the degree",
    ),
  );
  const notes = dom.appendChild(make("ul", "cm-chord-notes"));
  notes.setAttribute("aria-label", "Notes");
  for (const item of card.notes) {
    const row = notes.appendChild(make("li", ""));
    row.append(make("span", "", item.note), make("small", "muted", item.interval));
  }
  if (card.bass) dom.append(make("p", "", `Bass ${card.bass}`));
  if (card.diagram) {
    const figure = dom.appendChild(make("figure", ""));
    // Drawn by the server with the sheet's own diagram code; text is escaped there.
    figure.innerHTML = card.diagram.svg;
    if (card.diagram.frets) figure.setAttribute("aria-label", `Frets ${card.diagram.frets}`);
    figure.append(make("figcaption", "muted", card.diagram.label));
  }
  return dom;
}

/** The tooltip for the chord covering `pos`, or null. */
async function chordAt(
  view: EditorView,
  pos: number,
  options: () => OptionValues,
): Promise<Tooltip | null> {
  const doc = view.state.doc;
  const line = doc.lineAt(pos);
  if (!/\S/.test(line.text.charAt(pos - line.from))) return null;
  let card: ChordCard;
  try {
    card = await api.chordCard(doc.toString(), line.number, pos - line.from + 1, options());
  } catch {
    return null;
  }
  // Typed meanwhile: the answer is about text that is gone.
  if (!card.ok || view.state.doc !== doc) return null;
  return {
    pos: line.from + card.start,
    end: line.from + card.end,
    create: () => ({ dom: cardDom(card) }),
  };
}

const setCard = StateEffect.define<Tooltip | null>();

/** The card opened without a mouse; typing or moving away closes it. */
const openCard = StateField.define<Tooltip | null>({
  create: () => null,
  update(value, transaction) {
    if (transaction.docChanged || transaction.selection) value = null;
    for (const effect of transaction.effects) if (effect.is(setCard)) value = effect.value;
    return value;
  },
  provide: (field) => showTooltip.from(field),
});

function open(view: EditorView, pos: number, options: () => OptionValues) {
  const selection = view.state.selection;
  void chordAt(view, pos, options).then((tooltip) => {
    if (tooltip && view.state.selection === selection && !document.querySelector(OPEN_OVERLAY)) {
      view.dispatch({ effects: setCard.of(tooltip) });
    }
  });
}

/** The card for the chord at the cursor. */
export function showChordCard(view: EditorView, options: () => OptionValues): boolean {
  const head = view.state.selection.main.head;
  const line = view.state.doc.lineAt(head);
  // Right after a chord counts as on it.
  const after = /\S/.test(line.text.charAt(head - line.from));
  open(view, after || head === line.from ? head : head - 1, options);
  return true;
}

export function chordHover(options: () => OptionValues): Extension {
  const close = (view: EditorView) => {
    if (!view.state.field(openCard)) return false;
    view.dispatch({ effects: setCard.of(null) });
    return true;
  };
  // A finger has no hover: selecting a chord (double tap, long press) asks instead.
  const touchSelect = ViewPlugin.define(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    return {
      update(update: ViewUpdate) {
        if (!update.selectionSet || !isTouch()) return;
        clearTimeout(timer);
        const { from, to } = update.state.selection.main;
        if (from === to || to - from > 20) return;
        // The handles are still being dragged: wait until they rest.
        timer = setTimeout(() => open(update.view, from, options), 300);
      },
      destroy: () => clearTimeout(timer),
    };
  });
  // A card floats over everything: it closes when a sheet, menu or dialog opens.
  const yieldToOverlays = ViewPlugin.define((view) => {
    const watch = new MutationObserver(() => {
      const shown = view.state.field(openCard) || hasHoverTooltips(view.state);
      if (shown && document.querySelector(OPEN_OVERLAY)) {
        view.dispatch({ effects: [setCard.of(null), closeHoverTooltips] });
      }
    });
    watch.observe(document.body, { childList: true, subtree: true });
    return { destroy: () => watch.disconnect() };
  });
  return [
    yieldToOverlays,
    // Never two cards: the one from the keyboard wins over the pointer's.
    hoverTooltip(
      (view, pos, side) =>
        view.state.field(openCard) ? null : chordAt(view, side < 0 ? pos - 1 : pos, options),
      {
        hideOnChange: true,
        hideOn: (transaction) =>
          transaction.effects.some((effect) => effect.is(setCard) && effect.value !== null),
      },
    ),
    openCard,
    touchSelect,
    keymap.of([
      { key: "Alt-i", run: (view) => showChordCard(view, options) },
      { key: "Escape", run: close },
    ]),
    EditorView.domEventHandlers({
      blur: (_event, view) => {
        close(view);
      },
    }),
  ];
}
