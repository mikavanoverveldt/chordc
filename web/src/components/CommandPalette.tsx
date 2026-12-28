/** Ctrl+Shift+P or F1: every editor command and insert, filtered by typing. */
import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { selectNextOccurrence } from "@codemirror/search";
import { copyLineDown, deleteLine, moveLineDown, moveLineUp, selectAll } from "@codemirror/commands";
import type { Command as EditorCommand } from "@codemirror/view";
import { useEditor, type EditorContextValue } from "../app/store";
import { showChordCard } from "../editor/chordHover";
import { conversionOffers, degreeInsert, NO_KEY_MESSAGE } from "../lib/degrees";
import { downloadExport, EXPORT_FORMATS, toastExported, type ExportFormat } from "../lib/export";
import { INSERT_GROUPS } from "../lib/featureInserts";
import { readsGerman } from "../lib/frontmatter";
import { OPEN_OUTLINE } from "../lib/outline";
import { openQuickSwitcher } from "../lib/quickSwitcher";
import { copyAsText } from "../lib/textExport";
import { Modal } from "./Modal";

const OPEN_EVENT = "chordc:command-palette";

/**
 * For a menu or sheet that closes in the same event: one render, so the phone's
 * Back entry passes straight from it to the palette.
 */
export const openCommandPalette = () => window.dispatchEvent(new Event(OPEN_EVENT));

type Command = {
  label: string;
  run: () => void;
  keys?: string;
  /** What an insert writes. */
  code?: string;
  /** More words to find it by. */
  words?: string;
};

function listCommands(editor: EditorContextValue): Command[] {
  const tab = editor.activeTab;
  const list: Command[] = [];
  const add = (label: string, run: () => void, keys?: string, words?: string) =>
    list.push({ label, run, keys, words });
  /** A command that is a button already on screen: listed only while it can be pressed. */
  const press = (label: string, selector: string, keys?: string, words?: string) => {
    const button = document.querySelector<HTMLButtonElement>(selector);
    if (button && !button.disabled) add(label, () => button.click(), keys, words);
  };
  /** A command on the chart text, which a narrow window may have hidden behind the preview. */
  const edit = (label: string, run: () => void, keys?: string, words?: string) =>
    add(
      label,
      () => {
        if (editor.singlePane !== "preview") return run();
        editor.setSinglePane("editor");
        // The editor is not mounted behind the preview: wait for it, as a preview tap does.
        window.setTimeout(run, 50);
      },
      keys,
      words,
    );
  const source = (label: string, command: EditorCommand, keys: string) =>
    edit(label, () => {
      editor.editorRef.current?.run(command);
      editor.editorRef.current?.focus();
    }, keys);

  add("New chart", () => editor.setNewChartOpen(true), "Ctrl+N");
  add("Open demo sheets", () => editor.setDemosOpen(true), undefined,
    "help example tutorial syntax learn sample");
  if (tab) {
    add("Save", () => void editor.save(), "Ctrl+S");
    add("Save as…", () => void editor.saveAs(), undefined, "copy rename");
    press("Compile", '[data-testid="compile-button"]', "Ctrl+Enter", "preview");
    press("View sheet", '[data-testid="topbar-view"]', undefined, "play");
    press("Sheet options", ".sheet-options-button", undefined,
      "transpose key capo title artist font paper page");
    if (editor.compileStatus !== "error") {
      const download = async (format: ExportFormat) => {
        try {
          const { filename } = await downloadExport({
            format, source: tab.source, name: tab.name, compileOptions: editor.compileOptions,
          });
          toastExported(editor.toast, `Exported ${filename}`);
        } catch (failure) {
          editor.toast("Export failed: " + (failure as Error).message, "error");
        }
      };
      for (const format of EXPORT_FORMATS) {
        if (format.id === "chat") {
          const chart = { source: tab.source, name: tab.name, compileOptions: editor.compileOptions };
          add(format.label, () => void copyAsText([async () => chart], editor.toast), undefined, "export clipboard");
        } else add(`Export ${format.label}`, () => void download(format.id), undefined, "download");
      }
    }
  }
  add("Find a song", () => openQuickSwitcher(), "Ctrl+K", "open switch library");
  press("Open chart library", '[data-testid="topbar-home"]', undefined, "home songs back");
  add("Settings", editor.setOptionsOpen.bind(null, true), "Ctrl+,", "options theme preferences");
  add("Toggle file sidebar", editor.toggleSidebar, "Ctrl+B", "show hide files");
  if (tab) {
    const at = editor.tabs.findIndex((item) => item.id === tab.id);
    const step = (by: number) =>
      editor.activateTab(editor.tabs[(at + by + editor.tabs.length) % editor.tabs.length].id);
    if (editor.tabs.length > 1) {
      add("Next tab", () => step(1));
      add("Previous tab", () => step(-1));
    }
    add("Close tab", () => editor.closeTab(tab.id));

    edit("Undo", () => editor.editorRef.current?.undo(), "Ctrl+Z");
    edit("Redo", () => editor.editorRef.current?.redo(), "Ctrl+Y");
    edit("Find and replace", () => editor.editorRef.current?.openSearch(), "Ctrl+F", "search");
    edit("Sections", () => window.dispatchEvent(new Event(OPEN_OUTLINE)), "Ctrl+Shift+O",
      "outline jump move duplicate");
    edit("Comment or uncomment lines", () => editor.editorRef.current?.toggleComment(), "Ctrl+/",
      "mute section");
    edit("Format source", () => editor.editorRef.current?.formatSource(), undefined,
      "clean tidy whitespace trailing spaces blank lines");
    const scope = editor.editorRef.current?.hasSelectedLines() ? "selection" : "chart";
    for (const [way, semitones, arrow] of [["up", 1, "↑"], ["down", -1, "↓"]] as const) {
      edit(`Transpose ${scope} ${way}`, () => editor.editorRef.current?.transpose(semitones),
        `Ctrl+Alt+${arrow}`, "semitone key");
    }
    edit("Rename chord", () => editor.editorRef.current?.renameChord(), "F2", "replace");
    edit("Hear chord", () => editor.editorRef.current?.hearChord(), "Alt+Enter", "play sound");
    edit("Show chord card", () => editor.editorRef.current?.run(
      (view) => showChordCard(view, () => editor.compileOptions)), "Alt+I", "notes degree diagram");
    const german = readsGerman(editor.effective);
    for (const { label, run } of conversionOffers(editor.editorRef.current, german, editor.toast)) {
      add(label, run, undefined, "nashville degrees convert");
    }
    for (let degree = 1; degree <= 7; degree += 1) {
      edit(`Type chord ${degree} of the key`, () => {
        const view = editor.editorRef.current;
        if (!view) return;
        const { from, to } = view.selection();
        const { text, noKey } = degreeInsert(view.getValue(), from, to, degree, false, german);
        editor.insertText(text);
        if (noKey) editor.toast(NO_KEY_MESSAGE);
      }, `Alt+${degree}`, "degree number diatonic");
    }
    source("Select all", selectAll, "Ctrl+A");
    source("Select next occurrence", selectNextOccurrence, "Ctrl+D");
    source("Move line up", moveLineUp, "Alt+↑");
    source("Move line down", moveLineDown, "Alt+↓");
    source("Duplicate line", copyLineDown, "Shift+Alt+↓");
    source("Delete line", deleteLine, "Ctrl+Shift+K");
    edit("Fold all sections", () => editor.editorRef.current?.foldAll(), "Ctrl+Shift+[", "collapse");
    edit("Unfold all sections", () => editor.editorRef.current?.unfoldAll(), "Ctrl+Shift+]", "expand");
    press("Go to next problem", '.statusbar [title="Go to the next problem"]', undefined, "warning error");

    const preview = (label: string, name: string, keys: string) =>
      press(label, `.preview-toolbar [aria-label="${name}"]`, keys, "preview");
    preview("Zoom in", "Zoom in", "+");
    preview("Zoom out", "Zoom out", "-");
    preview("Fit width", "Fit width", "0");
    preview("Next page", "Next page", "Page Down");
    preview("Previous page", "Previous page", "Page Up");
  }

  const { syntaxHighlighting, hideFrontMatter, autoCompile } = editor.preferences;
  const toggle = (name: string, on: boolean, patch: Parameters<typeof editor.updatePreferences>[0]) =>
    add(`Turn ${name} ${on ? "off" : "on"}`, () => editor.updatePreferences(patch), undefined, "toggle");
  toggle("syntax highlighting", syntaxHighlighting, { syntaxHighlighting: !syntaxHighlighting });
  toggle("hide metadata", hideFrontMatter, { hideFrontMatter: !hideFrontMatter });
  toggle("auto compile", autoCompile, { autoCompile: !autoCompile });

  if (tab) {
    for (const group of INSERT_GROUPS) {
      for (const item of group.items) {
        edit(`Insert: ${item.label}`, () => editor.insertText(item.text), undefined,
          `${group.label} ${item.description}`);
        list[list.length - 1].code = item.text.trimEnd() || "␣";
      }
    }
  }
  return list;
}

/** Every typed word must occur; names that start with or hold the query come first. */
function filterCommands(commands: Command[], query: string): Command[] {
  const typed = query.trim().toLowerCase();
  const words = typed.split(/\s+/);
  const rank = ({ label }: Command) => {
    const name = label.toLowerCase().replace("insert: ", "");
    return name.startsWith(typed) ? 0 : name.includes(typed) ? 1 : 2;
  };
  return commands
    .filter((command) => {
      const text = `${command.label} ${command.words ?? ""} ${command.code ?? ""} ${command.keys ?? ""}`
        .toLowerCase();
      return words.every((word) => text.includes(word));
    })
    .sort((a, b) => (typed ? rank(a) - rank(b) : 0));
}

function Palette({ onClose }: { onClose: () => void }) {
  const editor = useEditor();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const found = filterCommands(listCommands(editor), query);
  const at = Math.min(active, found.length - 1);

  useEffect(() => {
    document.getElementById(`command-${at}`)?.scrollIntoView?.({ block: "nearest" });
  }, [at, query]);

  const run = (command: Command) => {
    onClose();
    // After the dialog has gone and given focus back, so the command can move it.
    // Rendered at once: a dialog it opens must take over the phone's Back entry.
    window.setTimeout(() => flushSync(command.run), 0);
  };

  return (
    <Modal title="Command palette" onClose={onClose} testId="command-palette">
      <input
        className="palette-input"
        type="text"
        role="combobox"
        aria-label="Search commands"
        aria-expanded="true"
        aria-controls="command-list"
        aria-autocomplete="list"
        aria-activedescendant={at >= 0 ? `command-${at}` : undefined}
        placeholder="Type a command or insert"
        autoComplete="off"
        autoCapitalize="off"
        spellCheck={false}
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setActive(0);
        }}
        onKeyDown={(event) => {
          if (event.nativeEvent.isComposing) return;
          const count = found.length;
          if (event.key === "ArrowDown" && count) setActive((at + 1) % count);
          else if (event.key === "ArrowUp" && count) setActive((at - 1 + count) % count);
          else if (event.key === "PageDown") setActive(Math.min(count - 1, at + 8));
          else if (event.key === "PageUp") setActive(Math.max(0, at - 8));
          else if (event.key === "Enter" && !event.ctrlKey && !event.metaKey) {
            if (found[at]) run(found[at]);
          } else return;
          event.preventDefault();
        }}
      />
      <div id="command-list" className="palette-list" role="listbox" aria-label="Commands">
        {found.map((command, index) => (
          <div
            key={command.label}
            id={`command-${index}`}
            className="more-menu-item"
            role="option"
            aria-selected={index === at}
            // The search box keeps focus, and with it the keys and the phone keyboard.
            onMouseDown={(event) => event.preventDefault()}
            onMouseMove={() => setActive(index)}
            onClick={() => run(command)}
          >
            <span className="palette-label">{command.label}</span>
            {command.code && <code aria-hidden="true">{command.code}</code>}
            {command.keys && <kbd className="menu-hint">{command.keys}</kbd>}
          </div>
        ))}
      </div>
      {!found.length && <p className="muted" role="status">No matching command</p>}
    </Modal>
  );
}

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const show = () => setOpen(true);
    const onKey = (event: KeyboardEvent) => {
      const shortcut =
        event.key === "F1" ||
        ((event.ctrlKey || event.metaKey) && event.shiftKey && event.key.toLowerCase() === "p");
      if (!shortcut || event.altKey) return;
      // Otherwise the browser opens its help or print window.
      event.preventDefault();
      if (document.querySelector('[data-testid="command-palette"]')) setOpen(false);
      // Not over another dialog or menu.
      else if (!document.querySelector('[role="menu"], [role="dialog"], dialog[open]')) show();
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener(OPEN_EVENT, show);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(OPEN_EVENT, show);
    };
  }, []);
  return open ? <Palette onClose={() => setOpen(false)} /> : null;
}
