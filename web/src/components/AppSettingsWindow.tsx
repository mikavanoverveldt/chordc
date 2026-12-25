import { LibraryBackup } from "./LibraryBackup";
import { useEditor } from "../app/store";
import { browserHost } from "../lib/host";
import {
  ACCENTS,
  APP_FONTS,
  DEFAULT_PREFERENCES,
  EDITOR_FONTS,
  type AutosaveMode,
  type NarrowBehaviour,
  type SidebarDefault,
  type ThemeChoice,
} from "../preferences/schema";
import { NumberField, Segmented, SettingsWindow, Switch, type SettingsRow, type SettingsSection } from "./SettingsWindow";

declare const __APP_VERSION__: string; // set in vite.config.ts

export function AppSettingsWindow() {
  const editor = useEditor();
  const preferences = editor.preferences;
  const update = editor.updatePreferences;

  const appearance: SettingsRow[] = [
    {
      id: "theme",
      label: "Theme",
      control: (
        <Segmented
          label="Theme"
          value={editor.resolvedTheme}
          choices={[["light", "Light"], ["dark", "Dark"]]}
          onChange={(theme) => update({ theme: theme as ThemeChoice })}
          onReselect={(theme) => update({ theme: theme as ThemeChoice })}
        />
      ),
    },
    {
      id: "accent",
      label: "Accent colour",
      below: (
        <div className="swatches" role="radiogroup" aria-label="Accent colour">
          {ACCENTS.map((accent) => {
            const name = accent[0].toUpperCase() + accent.slice(1);
            return (
              <label key={accent} title={name} data-accent={accent}>
                <input type="radio" name="accent" aria-label={name} checked={preferences.accent === accent} onChange={() => update({ accent })} />
                <span aria-hidden="true" />
              </label>
            );
          })}
        </div>
      ),
    },
    {
      id: "app-font",
      group: "Type",
      label: "App font",
      control: (
        <select
          aria-label="App font"
          value={preferences.appFont}
          onChange={(event) => update({ appFont: event.target.value })}
        >
          {APP_FONTS.map((font) => (
            <option key={font.id} value={font.id}>{font.label}</option>
          ))}
        </select>
      ),
    },
    {
      id: "editor-font",
      group: "Type",
      label: "Editor font",
      hint: "Chart source only.",
      control: (
        <select
          aria-label="Editor font"
          value={preferences.editorFont}
          onChange={(event) => update({ editorFont: event.target.value })}
        >
          {EDITOR_FONTS.map((font) => (
            <option key={font.id} value={font.id}>{font.label}</option>
          ))}
        </select>
      ),
    },
    {
      id: "editor-font-size",
      group: "Type",
      label: "Editor font size",
            control: (
        <span className="settings-inline">
          <input
            type="range"
            min={10}
            max={24}
            step={1}
            aria-label="Editor font size"
            value={preferences.editorFontSize}
            onChange={(event) => update({ editorFontSize: Number(event.target.value) })}
          />
          <output>{preferences.editorFontSize}px</output>
        </span>
      ),
    },
    {
      id: "reduce-motion",
      group: "Motion",
      label: "Reduce motion",
            control: (
        <Switch label="Reduce motion" checked={preferences.reduceMotion} onChange={(checked) => update({ reduceMotion: checked })} />
      ),
    },
  ];

  const layout: SettingsRow[] = [
    {
      id: "sidebar-default",
      group: "Panes",
      label: "Sidebar default",
            control: (
        <select
          aria-label="Sidebar default"
          value={preferences.sidebarDefault}
          onChange={(event) =>
            update({ sidebarDefault: event.target.value as SidebarDefault })
          }
        >
          <option value="remember">Remember last</option>
          <option value="open">Open</option>
          <option value="closed">Closed</option>
        </select>
      ),
    },
    {
      id: "split-ratio",
      group: "Panes",
      label: "Split ratio",
      hint: `Source ${Math.round(editor.splitPct)}%, preview ${100 - Math.round(editor.splitPct)}%.`,
      control: (
        <button type="button" className="button" onClick={() => editor.setSplitPct(50)}>
          Reset to 50 / 50
        </button>
      ),
    },
    {
      id: "narrow-behaviour",
      group: "Panes",
      label: "Narrow screens",
      hint: "Pane shown first.",
      control: (
        <select
          aria-label="Narrow screen behaviour"
          value={preferences.narrowBehaviour}
          onChange={(event) =>
            update({ narrowBehaviour: event.target.value as NarrowBehaviour })
          }
        >
          <option value="remember">Remember last</option>
          <option value="editor">Source</option>
          <option value="preview">Preview</option>
        </select>
      ),
    },
    {
      id: "hide-metadata",
      group: "Source",
      label: "Hide metadata",
      hint: "Hides the --- block. Edit it in Sheet options.",
      control: (
        <Switch label="Hide metadata" checked={preferences.hideFrontMatter} onChange={(checked) => update({ hideFrontMatter: checked })} />
      ),
    },
  ];

  const compileAndSave: SettingsRow[] = [
    {
      id: "auto-compile",
      group: "Compile",
      label: "Auto compile",
      control: (
        <Switch label="Auto compile" checked={preferences.autoCompile} onChange={(checked) => update({ autoCompile: checked })} />
      ),
    },
    {
      id: "auto-compile-delay",
      group: "Compile",
      label: "Auto compile delay",
      disabled: !preferences.autoCompile,
            control: (
        <span className="settings-inline">
          <input
            type="range"
            min={100}
            max={2000}
            step={50}
            aria-label="Auto compile delay in milliseconds"
            value={preferences.autoCompileDelayMs}
            onChange={(event) => update({ autoCompileDelayMs: Number(event.target.value) })}
          />
          <output>{preferences.autoCompileDelayMs} ms</output>
        </span>
      ),
    },
    {
      id: "autosave",
      group: "Save",
      label: "Autosave",
      hint: "Draft keeps a local copy. File overwrites the chart.",
      control: (
        <select
          aria-label="Autosave mode"
          value={preferences.autosave}
          onChange={(event) =>
            update({ autosave: event.target.value as AutosaveMode })
          }
        >
          <option value="off">Off</option>
          <option value="draft">Draft (local)</option>
          <option value="file">File ({editor.inDrive ? "in Drive" : "on disk"})</option>
        </select>
      ),
    },
    {
      id: "autosave-delay",
      group: "Save",
      label: "Autosave delay",
      hint: "300–10000 ms.",
      control: (
        <NumberField
          label="Autosave delay in milliseconds"
          min={300}
          max={10000}
          value={preferences.autosaveDelayMs}
          onCommit={(value) => update({ autosaveDelayMs: value })}
        />
      ),
    },
    {
      id: "syntax-highlighting",
      group: "Source",
      label: "Syntax highlighting",
            control: (
        <Switch label="Syntax highlighting" checked={preferences.syntaxHighlighting} onChange={(checked) => update({ syntaxHighlighting: checked })} />
      ),
    },
  ];

  if (editor.inDrive) {
    compileAndSave.push({
      id: "drive-pdf",
      group: "Save",
      label: "Keep a PDF next to each chart in Drive",
      control: (
        <Switch label="Keep a PDF next to each chart in Drive" checked={preferences.drivePdf} onChange={(checked) => update({ drivePdf: checked })} />
      ),
    });
  }

  // Each row's marker and reset compare against the shipped default.
  const keys = {
    theme: "theme",
    accent: "accent",
    "app-font": "appFont",
    "editor-font": "editorFont",
    "editor-font-size": "editorFontSize",
    "reduce-motion": "reduceMotion",
    "sidebar-default": "sidebarDefault",
    "narrow-behaviour": "narrowBehaviour",
    "hide-metadata": "hideFrontMatter",
    "auto-compile": "autoCompile",
    "auto-compile-delay": "autoCompileDelayMs",
    autosave: "autosave",
    "autosave-delay": "autosaveDelayMs",
    "syntax-highlighting": "syntaxHighlighting",
    "drive-pdf": "drivePdf",
  } as const;
  for (const row of [...appearance, ...layout, ...compileAndSave]) {
    if (row.id === "split-ratio") {
      row.changed = Math.round(editor.splitPct) !== 50;
      continue;
    }
    const key = keys[row.id as keyof typeof keys];
    row.changed = preferences[key] !== DEFAULT_PREFERENCES[key];
    row.onReset = () => update({ [key]: DEFAULT_PREFERENCES[key] });
  }

  const library: SettingsRow[] = [
    {
      id: "backup",
      label: "Backup",
      hint: "One zip with all charts, folders and compilations. Restoring adds what is missing and never overwrites.",
      below: <LibraryBackup />,
    },
  ];

  const about: SettingsRow[] = [
    {
      id: "version",
      label: "chordc",
      control: <output>Version {__APP_VERSION__}</output>,
    },
    {
      id: "changelog",
      label: "Changelog",
      hint: "What is new in each version.",
      control: (
        <a
          className="button"
          href={browserHost ? "./changelog.html" : "https://mikavanoverveldt.github.io/chordc/changelog.html"}
          target="_blank"
          rel="noreferrer"
        >
          Open changelog
        </a>
      ),
    },
    {
      id: "contact",
      label: "Contact",
      hint: "Report a problem or ask a question on GitHub.",
      control: (
        <a className="button" href="https://github.com/mikavanoverveldt/chordc/issues" target="_blank" rel="noreferrer">
          Open GitHub issues
        </a>
      ),
    },
    {
      id: "privacy",
      label: "Privacy",
      hint: "What chordc stores and sends.",
      control: (
        <a className="button" href="https://mikavanoverveldt.github.io/chordc/privacy.html" target="_blank" rel="noreferrer">
          Open privacy page
        </a>
      ),
    },
  ];

  const sections: SettingsSection[] = [
    { id: "appearance", label: "Appearance", rows: appearance },
    { id: "layout", label: "Layout", rows: layout },
    { id: "compile-save", label: "Compile and save", rows: compileAndSave },
    { id: "library", label: "Library", rows: library },
    { id: "about", label: "About", rows: about },
  ];

  return (
    <SettingsWindow
      open={editor.optionsOpen}
      title="App settings"
      sections={sections}
      testId="options-dialog"
      onClose={() => editor.setOptionsOpen(false)}
      onResetSection={(id) => {
        for (const row of sections.find((section) => section.id === id)?.rows ?? []) {
          if (!row.changed) continue;
          if (row.id === "split-ratio") editor.setSplitPct(50);
          else row.onReset?.();
        }
      }}
      onResetAll={() => {
        if (window.confirm("Reset every editor preference to its default?")) {
          editor.resetPreferences();
        }
      }}
      footerNote={<span title={editor.preferencesPath}>Saved as you change them.</span>}
    />
  );
}
