import { useEffect, useLayoutEffect, useRef } from "react";
import { EditorState, StateEffect, StateField, Compartment, RangeSet, Prec } from "@codemirror/state";
import {
  Decoration,
  EditorView,
  GutterMarker,
  drawSelection,
  dropCursor,
  gutterLineClass,
  highlightActiveLine,
  highlightActiveLineGutter,
  hoverTooltip,
  keymap,
  lineNumbers,
  rectangularSelection,
  tooltips,
  type DecorationSet,
} from "@codemirror/view";
import {
  defaultKeymap,
  history,
  historyField,
  historyKeymap,
  indentWithTab,
  isolateHistory,
  redo,
  undo,
} from "@codemirror/commands";
import { search, searchKeymap, highlightSelectionMatches, openSearchPanel } from "@codemirror/search";
import {
  autocompletion,
  completionKeymap,
  type CompletionContext,
  type CompletionResult,
} from "@codemirror/autocomplete";
import {
  bracketMatching,
  codeFolding,
  foldGutter,
  foldKeymap,
  foldEffect,
  foldService,
  unfoldAll,
  unfoldEffect,
} from "@codemirror/language";
import type { Diagnostic, OptionValues, TokenLine } from "../api/types";
import { useEditor } from "../app/store";
import {
  completionOptions,
  diagnosticRanges,
  insideFrontMatter,
  tokenRanges,
  whitespaceRanges,
} from "./decorations";
import { chordRename, openChordRename } from "./renameChord";
import { chartChords, keyAt, rankChords } from "./smartChords";
import { api } from "../api/client";
import { chordHover } from "./chordHover";
import { foldAt, foldableRanges, foldsContaining, isSectionLine } from "./folds";
import { commentToggle, toggleComment } from "./toggleComment";
import { formatSourceCommand } from "./formatSource";
import { isTouch } from "../lib/touch";
import { frontMatterLineCount, readsGerman } from "../lib/frontmatter";
import { selectedLines, transposeKeys, transposeSelection } from "./transposeSelection";
import { degreeKeys, NO_KEY_MESSAGE } from "../lib/degrees";
import { hearChord, hearChordExtension } from "../lib/hearChord";
import { stopAll } from "../lib/audio";

const setTokens = StateEffect.define<TokenLine[]>();
const setDiagnostics = StateEffect.define<Diagnostic[]>();

const tokenField = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update(value, transaction) {
    let next = value.map(transaction.changes);
    for (const effect of transaction.effects) {
      if (!effect.is(setTokens)) continue;
      const texts = transaction.state.doc.toString().split("\n");
      const marks = tokenRanges(effect.value, texts)
        .filter((range) => range.type && range.type !== "unknown")
        .map((range) =>
          Decoration.mark({ class: `cm-tok-${range.type}` }).range(range.from, range.to),
        );
      next = Decoration.set(marks, true);
    }
    return next;
  },
  provide: (field) => EditorView.decorations.from(field),
});

const diagnosticField = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update(value, transaction) {
    let next = value.map(transaction.changes);
    for (const effect of transaction.effects) {
      if (!effect.is(setDiagnostics)) continue;
      const doc = transaction.state.doc;
      const texts = doc.toString().split("\n");
      const ranges = diagnosticRanges(effect.value, texts);
      const marks = [];
      const seen = new Set<number>();
      for (const range of ranges) {
        const line = doc.lineAt(range.from);
        if (!seen.has(line.number)) {
          seen.add(line.number);
          marks.push(
            Decoration.line({ class: `cm-diag-line cm-diag-line-${range.severity}` }).range(line.from),
          );
        }
        marks.push(
          Decoration.mark({
            class: `cm-diag cm-diag-${range.severity}`,
            attributes: { "aria-label": range.message },
          }).range(range.from, range.to),
        );
      }
      next = Decoration.set(marks, true);
    }
    return next;
  },
  provide: (field) => [
    EditorView.decorations.from(field),
    gutterLineClass.from(field, (decorations) => {
      const marks = [];
      for (const cursor = decorations.iter(); cursor.value; cursor.next()) {
        const name = String(cursor.value.spec.class);
        if (!name.startsWith("cm-diag-line")) continue;
        marks.push((name.endsWith("error") ? errorGutter : warningGutter).range(cursor.from));
      }
      return RangeSet.of(marks, true);
    }),
  ],
});

/** Every message on the hovered line, in our own tooltip. */
const diagnosticTooltip = hoverTooltip((view, pos) => {
  const line = view.state.doc.lineAt(pos);
  const found: { message: string; error: boolean }[] = [];
  view.state.field(diagnosticField).between(line.from, line.to, (_from, _to, value) => {
    const message = value.spec.attributes?.["aria-label"];
    if (message) found.push({ message, error: value.spec.class.endsWith("error") });
  });
  if (!found.length) return null;
  return {
    pos,
    above: true,
    create() {
      const dom = document.createElement("div");
      dom.className = "cm-diag-tooltip";
      for (const item of found) {
        const row = dom.appendChild(document.createElement("p"));
        const tag = row.appendChild(document.createElement("strong"));
        tag.className = item.error ? "text-error" : "text-warning";
        tag.textContent = item.error ? "Error" : "Warning";
        row.append(item.message);
      }
      return { dom };
    },
  };
});

/** Lines taken by the leading `---` metadata block; the editor skips them. */
const frontMatterField = StateField.define<number>({
  create: (state) => frontMatterLineCount(state.doc.toString()),
  update(value, transaction) {
    return transaction.docChanged ? frontMatterLineCount(transaction.state.doc.toString()) : value;
  },
});

/** Start of the first body line, or -1 when there is nothing to hide. */
function bodyFrom(doc: EditorState["doc"], skip: number): number {
  return skip > 0 && skip < doc.lines ? doc.line(skip + 1).from : -1;
}

/** Replaces the metadata lines with nothing: no text, no gutter, no fold marker. */
const hiddenMetadataField = StateField.define<DecorationSet>({
  create: (state) => hiddenMetadata(state),
  update: (value, transaction) => (transaction.docChanged ? hiddenMetadata(transaction.state) : value),
  provide: (field) => [
    EditorView.decorations.from(field),
    EditorView.atomicRanges.of((view) => view.state.field(field)),
  ],
});

function hiddenMetadata(state: EditorState): DecorationSet {
  const skip = state.field(frontMatterField);
  if (bodyFrom(state.doc, skip) < 0) return Decoration.none;
  return Decoration.set(Decoration.replace({ block: true }).range(0, state.doc.line(skip).to));
}

/** Keep the caret and selection in the body so typing never lands in hidden lines. */
const caretOutOfMetadata = EditorState.transactionFilter.of((transaction) => {
  if (!transaction.selection && !transaction.docChanged) return transaction;
  const doc = transaction.newDoc;
  const start = bodyFrom(doc, frontMatterLineCount(doc.toString()));
  const { anchor, head } = transaction.newSelection.main;
  if (start < 0 || (anchor >= start && head >= start)) return transaction;
  return [
    transaction,
    { selection: { anchor: Math.max(start, anchor), head: Math.max(start, head) }, sequential: true },
  ];
});

const metadataCompartment = new Compartment();
function metadataExtensions(hidden: boolean) {
  return hidden ? [hiddenMetadataField, caretOutOfMetadata] : [];
}

const whitespaceField = StateField.define<DecorationSet>({
  create: (state) => buildWhitespace(state.doc.toString()),
  update(value, transaction) {
    if (!transaction.docChanged) return value.map(transaction.changes);
    return buildWhitespace(transaction.state.doc.toString());
  },
  provide: (field) => EditorView.decorations.from(field),
});

function buildWhitespace(source: string): DecorationSet {
  const lines = source.split("\n");
  const skip = frontMatterLineCount(source);
  const marks = [];
  let offset = 0;
  for (const [index, text] of lines.entries()) {
    if (index < skip) {
      offset += text.length + 1;
      continue;
    }
    const trimmed = text.trimStart();
    const isText = trimmed.startsWith("-") || trimmed.startsWith(";");
    for (const range of whitespaceRanges(text, offset, isText)) {
      marks.push(
        Decoration.mark({
          class: range.kind === "tab" ? "cm-ws-tab" : "cm-ws-gap",
          attributes: {
            title:
              range.kind === "tab"
                ? "Tab character (counts as one column)"
                : "Double space: splits this line into columns",
          },
        }).range(range.from, range.to),
      );
    }
    offset += text.length + 1;
  }
  return Decoration.set(marks, true);
}

class LineClass extends GutterMarker {
  constructor(readonly elementClass: string) {
    super();
  }
}
const sectionGutter = new LineClass("cm-gutter-section");
const warningGutter = new LineClass("cm-gutter-warning");
const errorGutter = new LineClass("cm-gutter-error");

const SECTION_HEADER = /^\s*(?:[biur]*[:=]|\+(?!\s*\d))/;
const sectionLine = Decoration.line({ class: "cm-line-section" });
const metaLine = Decoration.line({ class: "cm-line-meta" });

/** Space and a rule above each section; the metadata block is set back. */
function buildStructure(state: EditorState) {
  const skip = state.field(frontMatterField);
  const lines = [];
  const gutters = [];
  for (let number = 1; number <= state.doc.lines; number += 1) {
    const line = state.doc.line(number);
    if (number <= skip) lines.push(metaLine.range(line.from));
    else if (number > skip + 1 && (SECTION_HEADER.test(line.text) || isSectionLine(line.text))) {
      lines.push(sectionLine.range(line.from));
      gutters.push(sectionGutter.range(line.from));
    }
  }
  return { lines: Decoration.set(lines), gutters: RangeSet.of(gutters) };
}

const structureField = StateField.define<ReturnType<typeof buildStructure>>({
  create: buildStructure,
  update: (value, transaction) => (transaction.docChanged ? buildStructure(transaction.state) : value),
  provide: (field) => [
    EditorView.decorations.from(field, (value) => value.lines),
    gutterLineClass.from(field, (value) => value.gutters),
  ],
});

function foldMarker(open: boolean): HTMLElement {
  const span = document.createElement("span");
  span.className = open ? "cm-fold-marker" : "cm-fold-marker is-closed";
  span.title = open ? "Fold section" : "Unfold section";
  span.innerHTML = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3 4.5 6 7.5 9 4.5"/></svg>';
  return span;
}

const folding = codeFolding({
  preparePlaceholder: (state, range) =>
    state.doc.lineAt(range.to).number - state.doc.lineAt(range.from).number,
  placeholderDOM(_view, onclick, count: number) {
    const button = document.createElement("span");
    button.className = "cm-foldPlaceholder";
    button.textContent = `${Math.max(1, count)} ${count > 1 ? "lines" : "line"}`;
    button.title = "Unfold section";
    button.onclick = onclick;
    return button;
  },
});

const phrases = EditorState.phrases.of({
  next: "Next",
  previous: "Previous",
  all: "Select all",
  "match case": "Match case",
  regexp: "Regex",
  "by word": "Whole word",
  replace: "Replace",
  "replace all": "Replace all",
});

const sectionFolding = foldService.of((state, lineStart) => {
  const line = state.doc.lineAt(lineStart);
  return foldAt(state.doc.toString(), line.from);
});

/** Fold every section, page break and the front matter block. */
function foldAllSections(view: EditorView): boolean {
  const source = view.state.doc.toString();
  const effects = foldableRanges(source).map((range) =>
    foldEffect.of({
      from: Math.min(range.from, view.state.doc.length),
      to: Math.min(range.to, view.state.doc.length),
    }),
  );
  if (!effects.length) return false;
  view.dispatch({ effects });
  return true;
}

function unfoldEverything(view: EditorView): boolean {
  return unfoldAll(view);
}

/**
 * A phone has no Escape, and Enter has to make a new line: completions are
 * accepted by tapping them. The popup also stays inside what the keyboard leaves visible.
 */
const touchExtensions = [
  Prec.highest(keymap.of(completionKeymap.filter((binding) => binding.key !== "Enter"))),
  tooltips({
    tooltipSpace: () => {
      const seen = window.visualViewport;
      const top = seen?.offsetTop ?? 0;
      return { top, left: 0, right: window.innerWidth, bottom: top + (seen?.height ?? window.innerHeight) };
    },
  }),
];

/** Visual syntax layers, switched off as one unit by the preference. */
const highlightCompartment = new Compartment();
const historyCompartment = new Compartment();
function highlightExtensions(enabled: boolean) {
  return enabled ? [tokenField, structureField, whitespaceField] : [];
}

/** What each tab's editor looked like when it was last unmounted. */
const remembered = new Map<string, { json: { doc: string }; scroll: StateEffect<unknown> }>();

export function CodeMirrorEditor() {
  const editor = useEditor();
  const hostRef = useRef<HTMLDivElement | null>(null);
  const viewRef = useRef<EditorView | null>(null);
  const callbacksRef = useRef({
    onChange: editor.setSource,
    onCursorLine: editor.setActiveLine,
    vocabulary: editor.vocabulary,
    toast: editor.toast,
    compileOptions: editor.compileOptions,
    german: false,
  });
  callbacksRef.current = {
    onChange: editor.setSource,
    onCursorLine: editor.setActiveLine,
    vocabulary: editor.vocabulary,
    toast: editor.toast,
    compileOptions: editor.compileOptions,
    german: readsGerman(editor.effective),
  };

  useEffect(() => {
    if (!hostRef.current) return;
    const completionSource = async (context: CompletionContext): Promise<CompletionResult | null> => {
      const word = context.matchBefore(/[\w#:./-]*/);
      if (!word || (word.from === word.to && !context.explicit)) return null;
      // ``!f`` is a mark: offering words there would turn it into ``!fermata`` on Enter.
      if (context.state.sliceDoc(word.from - 1, word.from) === "!") return null;
      const before = context.state.doc.sliceString(0, context.pos);
      // Words on a ~ line are lyrics, so Enter must not complete them; chords in [ ] still do.
      const typed = before.slice(context.state.doc.lineAt(context.pos).from);
      if (!context.explicit && /^\s*~/.test(typed) && !/\[[^\]]*$/.test(typed)) return null;
      // On touch, lyric, literal and comment lines are prose: no popup unasked.
      const prose = /^\s*(?:[biur]*[-;]|#)/.test(context.state.doc.lineAt(context.pos).text);
      if (isTouch() && !context.explicit && prose && !insideFrontMatter(before)) return null;
      let options = completionOptions(
        callbacksRef.current.vocabulary,
        insideFrontMatter(before),
        before.slice(before.lastIndexOf("\n") + 1),
      );
      if (!insideFrontMatter(before)) {
        const source = context.state.doc.toString();
        // The word being edited is blanked, both sides of the caret, so it does not count.
        const tail =
          word.from < word.to ? /^[\w#:./-]*/.exec(source.slice(word.to))![0].length : 0;
        const end = word.to + tail;
        const rest = source.slice(0, word.from) + " ".repeat(end - word.from) + source.slice(end);
        const found = await api.tokens(rest).catch(() => ({ lines: [] }));
        options = rankChords(
          options,
          chartChords(rest, found.lines),
          keyAt(source, before),
          callbacksRef.current.german,
        );
      }
      return {
        from: word.from,
        // One lookup per word; typing on only filters.
        validFor: /^[\w#:./-]*$/,
        options: options.map((option) => ({
          label: option.label,
          type: option.type,
          detail: option.detail,
          apply: option.apply,
          boost: option.boost,
        })),
      };
    };

    for (const id of remembered.keys()) {
      if (!editor.tabs.some((tab) => tab.id === id)) remembered.delete(id);
    }
    const doc = editor.activeTab?.source ?? "";
    let saved = remembered.get(editor.activeTab?.id ?? "");
    // A chart reloaded from disk meanwhile starts fresh: undo must not revive older text.
    if (saved?.json.doc !== doc) saved = undefined;
    const restored = saved && EditorState.fromJSON(saved.json, {}, { history: historyField });
    const past = restored?.field(historyField);

    // A blank chart is waiting for its first chords.
    const blank = !restored && doc.endsWith("\n: Verse\n");

    const touch = isTouch();
    // Sounds follow the sheet's note reading, wherever that is set.
    const hearOptions = (): OptionValues => {
      const { compileOptions, german } = callbacksRef.current;
      return german ? { ...compileOptions, note_reading: "german" } : compileOptions;
    };
    const transpose = (semitones: number) => {
      const view = viewRef.current;
      const { toast, compileOptions } = callbacksRef.current;
      if (view) void transposeSelection(view, semitones, toast, compileOptions);
    };
    const state = EditorState.create({
      doc,
      selection: restored?.selection ?? (blank ? { anchor: doc.length } : undefined),
      extensions: [
        frontMatterField,
        metadataCompartment.of(metadataExtensions(editor.preferences.hideFrontMatter)),
        // Numbering starts at the first line after the metadata block.
        lineNumbers({
          formatNumber: (number, state) => {
            const skip = state.field(frontMatterField);
            return number <= skip ? "" : String(number - skip);
          },
        }),
        highlightActiveLineGutter(),
        highlightActiveLine(),
        // Fingers get the native caret, selection handles and copy/paste bar.
        touch ? touchExtensions : [drawSelection(), rectangularSelection()],
        dropCursor(),
        // Inside the compartment, so clearing history also drops the restored one.
        historyCompartment.of([history(), past ? historyField.init(() => past) : []]),
        bracketMatching(),
        folding,
        foldGutter({ markerDOM: foldMarker }),
        sectionFolding,
        autocompletion({
          override: [completionSource],
          activateOnTyping: true,
          icons: false,
          defaultKeymap: !touch,
        }),
        search({ top: true }),
        phrases,
        highlightSelectionMatches(),
        highlightCompartment.of(highlightExtensions(editor.preferences.syntaxHighlighting)),
        diagnosticField,
        diagnosticTooltip,
        chordRename,
        chordHover(() => callbacksRef.current.compileOptions),
        EditorView.lineWrapping,
        // Before defaultKeymap, which binds Mod-/ too.
        commentToggle,
        degreeKeys(
          () => callbacksRef.current.toast(NO_KEY_MESSAGE),
          () => callbacksRef.current.german,
        ),
        // Before the default keys, which also know Alt+Enter in the search panel.
        hearChordExtension(hearOptions),
        keymap.of([
          indentWithTab,
          ...transposeKeys(transpose),
          ...defaultKeymap,
          ...historyKeymap,
          ...searchKeymap,
          { key: "Mod-Shift-[", run: foldAllSections },
          { key: "Mod-Shift-]", run: unfoldEverything },
          ...foldKeymap,
        ]),
        EditorView.updateListener.of((update) => {
          if (update.docChanged) {
            callbacksRef.current.onChange(update.state.doc.toString());
          }
          if (update.selectionSet || update.docChanged) {
            const head = update.state.selection.main.head;
            callbacksRef.current.onCursorLine(update.state.doc.lineAt(head).number);
          }
        }),
      ],
    });
    const view = new EditorView({ state, parent: hostRef.current, scrollTo: saved?.scroll });
    viewRef.current = view;
    // The keyboard shrinks the editor; keep the caret in what is left.
    let height = 0;
    const resized =
      touch && typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(([entry]) => {
            const next = entry.contentRect.height;
            if (next < height && view.hasFocus) {
              view.dispatch({ effects: EditorView.scrollIntoView(view.state.selection.main.head) });
            }
            height = next;
          })
        : null;
    resized?.observe(view.dom);
    if (blank) view.focus();
    if (restored) callbacksRef.current.onCursorLine(state.doc.lineAt(state.selection.main.head).number);
    editor.editorRef.current = {
      insert(text) {
        const selection = view.state.selection.main;
        view.dispatch({
          changes: { from: selection.from, to: selection.to, insert: text },
          selection: { anchor: selection.from + text.length },
          scrollIntoView: true,
        });
        view.focus();
      },
      selection() {
        const { from, to } = view.state.selection.main;
        return { from, to };
      },
      edit(changes) {
        const set = view.state.changes(changes);
        const { from, to } = view.state.selection.main;
        view.dispatch({
          changes: set,
          selection: { anchor: set.mapPos(from, -1), head: set.mapPos(to, 1) },
          annotations: isolateHistory.of("full"),
        });
        view.focus();
      },
      replaceAll(text) {
        view.dispatch({
          changes: { from: 0, to: view.state.doc.length, insert: text },
          // A form edit is its own undo step, even right after typing.
          annotations: isolateHistory.of("full"),
        });
      },
      jumpToLine(line, column, length = 0) {
        const number = Math.max(1, Math.min(view.state.doc.lines, line));
        const docLine = view.state.doc.line(number);
        const position = Math.min(
          docLine.to,
          docLine.from + Math.max(0, (column || 1) - 1),
        );
        // Reveal folded sections that hide the target line.
        const effects = foldsContaining(
          view.state.doc.toString(),
          docLine.from,
          docLine.to + 1,
        ).map((range) => unfoldEffect.of(range));
        view.dispatch({
          selection: { anchor: position, head: Math.min(docLine.to, position + length) },
          effects: [...effects, EditorView.scrollIntoView(position, { y: "center" })],
        });
        view.focus();
      },
      placeCursorAt(clientX, clientY) {
        const position = view.posAtCoords({ x: clientX, y: clientY });
        if (position === null) return;
        // A right click inside the selection keeps it, for the menu to act on.
        const inside = view.state.selection.ranges.some(
          (range) => !range.empty && position >= range.from && position <= range.to,
        );
        if (!inside) view.dispatch({ selection: { anchor: position } });
        view.focus();
      },
      foldAll() {
        foldAllSections(view);
      },
      unfoldAll() {
        unfoldEverything(view);
      },
      replaceRange(start, end, text) {
        const from = Math.max(0, Math.min(view.state.doc.length, start));
        const to = Math.max(from, Math.min(view.state.doc.length, end));
        view.dispatch({
          changes: { from, to, insert: text },
          selection: { anchor: from + text.length },
        });
      },
      focus() {
        view.focus();
      },
      blur() {
        view.contentDOM.blur();
      },
      undo() {
        undo(view);
      },
      redo() {
        redo(view);
      },
      openSearch() {
        openSearchPanel(view);
      },
      renameChord() {
        openChordRename(view);
      },
      transpose,
      hasSelectedLines() {
        return selectedLines(view.state) !== null;
      },
      toggleComment() {
        toggleComment(view);
      },
      formatSource() {
        const source = view.state.doc.toString();
        void api
          .tokens(source)
          .catch((): { lines: TokenLine[] } => ({ lines: [] }))
          .then(({ lines }) => {
            if (view.state.doc.toString() === source) formatSourceCommand(lines)(view);
            view.focus();
          });
      },
      hearChord() {
        void hearChord(view, view.state.selection.main.head, hearOptions());
      },
      run(command) {
        command(view);
      },
      getValue() {
        return view.state.doc.toString();
      },
      getCursorLine() {
        return view.state.doc.lineAt(view.state.selection.main.head).number;
      },
    };
    return () => {
      stopAll();
      resized?.disconnect();
      editor.editorRef.current = null;
      view.destroy();
      viewRef.current = null;
    };
    // The view is created once; external state is synchronised by the effects below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // A layout cleanup runs while the view is still on screen, so scroll can be read.
  const tabIdRef = useRef(editor.activeTab?.id);
  useLayoutEffect(
    () => () => {
      const view = viewRef.current;
      if (!view || !tabIdRef.current) return;
      remembered.set(tabIdRef.current, {
        json: view.state.toJSON({ history: historyField }),
        scroll: view.scrollSnapshot(),
      });
    },
    [],
  );

  const { source = "", revision, conflict } = editor.activeTab ?? {};
  const previousRef = useRef({ revision, conflict });
  useEffect(() => {
    const view = viewRef.current;
    const previous = previousRef.current;
    previousRef.current = { revision, conflict };
    if (!view || view.state.doc.toString() === source) return;
    view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: source } });
    // After a quiet reload from disk, undo must not bring the older text back:
    // autosave would write it over the newer file.
    if (revision !== previous.revision && !previous.conflict) {
      view.dispatch({ effects: historyCompartment.reconfigure([]) });
      view.dispatch({ effects: historyCompartment.reconfigure(history()) });
    }
  }, [source, revision, conflict]);

  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    view.dispatch({ effects: setTokens.of(editor.tokens) });
  }, [editor.tokens]);

  // Toggling highlighting reconfigures the view in place so the cursor,
  // selection and scroll position survive; decorations are cleared when off.
  const syntaxHighlighting = editor.preferences.syntaxHighlighting;
  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    const scrollTop = view.scrollDOM.scrollTop;
    view.dispatch({
      effects: [
        highlightCompartment.reconfigure(highlightExtensions(syntaxHighlighting)),
        setTokens.of(syntaxHighlighting ? editor.tokens : []),
      ],
    });
    view.scrollDOM.scrollTop = scrollTop;
    // `editor.tokens` is handled by its own effect; only the flag matters here.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [syntaxHighlighting]);

  const hideFrontMatter = editor.preferences.hideFrontMatter;
  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    view.dispatch({ effects: metadataCompartment.reconfigure(metadataExtensions(hideFrontMatter)) });
    // Move a caret that was inside the now-hidden block into the body.
    if (hideFrontMatter) view.dispatch({ selection: view.state.selection });
  }, [hideFrontMatter]);

  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    view.dispatch({ effects: setDiagnostics.of(editor.compile?.diagnostics ?? []) });
  }, [editor.compile?.diagnostics]);


  return (
    <div
      ref={hostRef}
      className="cm-host"
      data-testid="editor"
      aria-label="Chord sheet source"
    />
  );
}
