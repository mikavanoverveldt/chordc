import { useRef, useState, type CSSProperties, type ReactNode } from "react";
import { useEditor } from "../app/store";
import {
  contrastRatio,
  customThemeById,
  isRecord,
  normalizePreferences,
  resolvedBase,
  resolvedTokens,
  type CustomTheme,
  type ThemeToken,
} from "../preferences/schema";
import { downloadText } from "../lib/utils";
import { AlertIcon } from "./icons";

/** Label, where the colour shows, and the background it has to read against. */
const ROLES: Record<ThemeToken, [label: string, use: string, on?: ThemeToken]> = {
  "--bg": ["Background", "Top bar and library"],
  "--surface": ["Surface", "Sidebar, menus, dialogs"],
  "--surface-2": ["Raised surface", "Dialog footers and side rails"],
  "--border": ["Border", "Dividers and control outlines"],
  "--preview-backdrop": ["Preview backdrop", "Desk behind the sheet"],
  "--text": ["Text", "Everything you read", "--surface"],
  "--text-muted": ["Muted text", "Hints, counts and dates", "--surface"],
  "--accent": ["Accent", "Primary buttons and focus", "--surface"],
  "--accent-text": ["Text on accent", "Labels on primary buttons", "--accent"],
  "--danger": ["Danger", "Errors and delete", "--surface"],
  "--warning": ["Warning", "Compiler warnings", "--surface"],
  "--success": ["Success", "Saved and compiled", "--surface"],
  "--editor-bg": ["Editor background", "Source pane and text fields"],
  "--editor-gutter": ["Gutter", "Line number column"],
  "--editor-selection": ["Selection", "Selected source text"],
  "--syn-chord": ["Chords", "Chord symbols", "--editor-bg"],
  "--syn-section": ["Sections", "Section headings", "--editor-bg"],
  "--syn-comment": ["Comments", "Comment lines", "--editor-bg"],
  "--syn-annotation": ["Annotations", "Notes and lyrics", "--editor-bg"],
  "--syn-frontmatter": ["Metadata", "The --- block", "--editor-bg"],
  "--syn-repeat": ["Repeats and voltas", "Repeat counts and endings", "--editor-bg"],
  "--syn-marker": ["Markers", "Page breaks and navigation", "--editor-bg"],
};

const TOKEN_GROUPS: Array<{ label: string; tokens: ThemeToken[] }> = [
  { label: "Surfaces", tokens: ["--bg", "--surface", "--surface-2", "--border", "--preview-backdrop"] },
  { label: "Text and actions", tokens: ["--text", "--text-muted", "--accent", "--accent-text", "--danger", "--warning", "--success"] },
  { label: "Editor", tokens: ["--editor-bg", "--editor-gutter", "--editor-selection"] },
  { label: "Source syntax", tokens: ["--syn-chord", "--syn-section", "--syn-comment", "--syn-annotation", "--syn-frontmatter", "--syn-repeat", "--syn-marker"] },
];

/** WCAG ratio when the role is too faint on its background, else null. */
function lowContrast(token: ThemeToken, tokens: Record<ThemeToken, string>): number | null {
  const on = ROLES[token][2];
  if (!on) return null;
  const ratio = contrastRatio(tokens[token], tokens[on]);
  // Status colours mark icons and short labels, so 3:1 is enough for them.
  const needed = ["--danger", "--warning", "--success"].includes(token) ? 3 : 4.5;
  return ratio !== null && ratio < needed ? ratio : null;
}

/** A miniature of the editor and the sheet, painted from one theme's colours. */
function Miniature({ tokens }: { tokens: Record<ThemeToken, string> }) {
  return (
    <span className="theme-mini" style={tokens as CSSProperties} aria-hidden="true">
      <span className="mini-bar"><i /></span>
      <span className="mini-editor"><i className="mini-section" /><i /><i className="mini-comment" /></span>
      <span className="mini-desk"><span className="mini-paper"><i /><i /><i /></span></span>
    </span>
  );
}

export function ThemeGallery() {
  const { preferences, updatePreferences } = useEditor();
  const card = (id: string, name: string, preview: ReactNode) => (
    <button
      key={id}
      type="button"
      className="theme-card"
      aria-pressed={preferences.theme === id}
      title={name}
      onClick={() => updatePreferences({ theme: id })}
    >
      {preview}
      <span className="theme-card-name">{name}</span>
    </button>
  );
  const tokensFor = (theme: string, systemDark = false) => resolvedTokens({ ...preferences, theme }, systemDark);
  return (
    <div className="theme-gallery" role="group" aria-label="Theme">
      {card("system", "System", (
        <span className="theme-split">
          <Miniature tokens={tokensFor("light")} />
          <Miniature tokens={tokensFor("dark")} />
        </span>
      ))}
      {card("light", "Light", <Miniature tokens={tokensFor("light")} />)}
      {card("dark", "Dark", <Miniature tokens={tokensFor("dark")} />)}
      {preferences.customThemes.map((theme) => card(theme.id, theme.name, <Miniature tokens={tokensFor(theme.id)} />))}
    </div>
  );
}

/** "Name", "Name 2", "Name 3"…: the picker never shows two entries alike. */
function distinctName(name: string, themes: CustomTheme[]): string {
  const taken = new Set(["system", "light", "dark", ...themes.map((theme) => theme.name.toLowerCase())]);
  const base = name.trim().slice(0, 76) || "Imported theme";
  let next = base;
  for (let n = 2; taken.has(next.toLowerCase()); n += 1) next = `${base} ${n}`;
  return next;
}

function slug(name: string, existing: string[]): string {
  const base =
    name
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 40) || "custom";
  if (!existing.includes(base) && base !== "light" && base !== "dark" && base !== "system") {
    return base;
  }
  let n = 2;
  while (existing.includes(`${base}-${n}`)) n += 1;
  return `${base}-${n}`;
}

export function ThemeEditor() {
  const editor = useEditor();
  const preferences = editor.preferences;
  const selected = customThemeById(preferences, preferences.theme);
  const base = selected?.base ?? resolvedBase(preferences, editor.resolvedTheme === "dark");
  const resolved = resolvedTokens(preferences, editor.resolvedTheme === "dark");
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [error, setError] = useState<string | null>(null);

  const replaceTheme = (next: CustomTheme, select = true) => {
    editor.updatePreferences({
      customThemes: preferences.customThemes.map((theme) =>
        theme.id === next.id ? next : theme,
      ),
      ...(select ? { theme: next.id } : {}),
    });
  };

  const createTheme = () => {
    const name = window.prompt("Name the new custom theme:", "My theme");
    if (!name?.trim()) return;
    const ids = preferences.customThemes.map((theme) => theme.id);
    const id = slug(name, ids);
    const theme: CustomTheme = {
      id,
      name: distinctName(name, preferences.customThemes),
      base,
      tokens: { ...resolved },
    };
    editor.updatePreferences({
      customThemes: [...preferences.customThemes, theme],
      theme: id,
    });
    setError(null);
  };

  const duplicateTheme = () => {
    if (!selected) return;
    const ids = preferences.customThemes.map((theme) => theme.id);
    const name = distinctName(`${selected.name} copy`, preferences.customThemes);
    const id = slug(name, ids);
    const theme: CustomTheme = {
      ...selected,
      id,
      name,
    };
    editor.updatePreferences({
      customThemes: [...preferences.customThemes, theme],
      theme: id,
    });
  };

  const renameTheme = () => {
    if (!selected) return;
    const name = window.prompt("Rename theme:", selected.name);
    if (!name?.trim()) return;
    replaceTheme({ ...selected, name: name.trim().slice(0, 80) });
  };

  const deleteTheme = () => {
    if (!selected) return;
    if (!window.confirm(`Delete the custom theme “${selected.name}”?`)) return;
    editor.updatePreferences({
      customThemes: preferences.customThemes.filter((theme) => theme.id !== selected.id),
      theme: selected.base,
    });
  };

  const setToken = (token: ThemeToken, value: string) => {
    if (!selected) return;
    replaceTheme({ ...selected, tokens: { ...selected.tokens, [token]: value } });
  };

  const toggleTheme = () => {
    if (!selected) return;
    const ids = preferences.customThemes.map((theme) => theme.id);
    const base = selected.base === "light" ? "dark" : "light";
    const name = distinctName(`${selected.name} ${base}`, preferences.customThemes);
    const id = slug(name, ids);
    const theme: CustomTheme = {
      ...selected,
      id,
      name,
      base,
      tokens: {},
    };
    editor.updatePreferences({
      customThemes: [...preferences.customThemes, theme],
      theme: id,
    });
  };

  const exportTheme = () => {
    if (!selected) return;
    downloadText(
      JSON.stringify({ version: 1, theme: selected }, null, 2) + "\n",
      `chordc-theme-${selected.id}.json`,
      "application/json",
    );
  };

  const importTheme = async (file: File) => {
    try {
      const parsed: unknown = JSON.parse(await file.text());
      const rawTheme = isRecord(parsed) && isRecord(parsed.theme) ? parsed.theme : parsed;
      if (!isRecord(rawTheme)) throw new Error("expected a theme object");
      const ids = preferences.customThemes.map((theme) => theme.id);
      const name = distinctName(String(rawTheme.name ?? ""), preferences.customThemes);
      const candidate = { ...rawTheme, name, id: slug(name, ids) };
      const normalized = normalizePreferences({
        theme: candidate.id,
        customThemes: [candidate],
      });
      if (normalized.issues.length || normalized.preferences.customThemes.length !== 1) {
        throw new Error(
          normalized.issues[0]?.message || "the theme could not be validated",
        );
      }
      const theme = normalized.preferences.customThemes[0];
      editor.updatePreferences({
        customThemes: [...preferences.customThemes, theme],
        theme: theme.id,
      });
      setError(null);
      editor.toast(`Imported theme ${theme.name}`, "success");
    } catch (cause) {
      setError(`Theme import failed: ${cause instanceof Error ? cause.message : String(cause)}`);
    }
  };

  const colours = selected ? { ...resolved, ...selected.tokens } : resolved;
  const warnings = selected
    ? (Object.keys(ROLES) as ThemeToken[]).filter((token) => lowContrast(token, colours) !== null)
    : [];

  return (
    <div className="theme-editor" data-testid="theme-editor">
      <h4 className="settings-group-title">Custom themes</h4>
      <div className="theme-editor-actions">
        <button type="button" className="button" onClick={createTheme}>New theme</button>
        <button type="button" className="button" onClick={() => fileRef.current?.click()}>Import theme</button>
        {selected && (
          <>
            <button type="button" className="button" onClick={duplicateTheme}>Duplicate</button>
            <button type="button" className="button" onClick={renameTheme}>Rename</button>
            <button type="button" className="button" onClick={toggleTheme}>
              {selected.base === "dark" ? "Make light" : "Make dark"}
            </button>
            <button type="button" className="button" onClick={exportTheme}>Export theme</button>
            <button type="button" className="button danger" onClick={deleteTheme}>Delete</button>
          </>
        )}
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}

      {selected ? (
        <>
          <div className="theme-editor-meta">
            <label className="form-field">
              <span>Name</span>
              {/* Committed on leaving the field: saving each keystroke trimmed spaces and dropped an emptied theme. */}
              <input
                key={`${selected.id}:${selected.name}`}
                aria-label="Custom theme name"
                enterKeyHint="done"
                defaultValue={selected.name}
                maxLength={80}
                onBlur={(event) => {
                  const name = event.target.value.trim();
                  if (name && name !== selected.name) replaceTheme({ ...selected, name });
                  else event.target.value = selected.name;
                }}
                onKeyDown={(event) => { if (event.key === "Enter") event.currentTarget.blur(); }}
              />
            </label>
            <label className="form-field">
              <span>Base</span>
              <select
                aria-label="Custom theme base"
                value={selected.base}
                onChange={(event) =>
                  replaceTheme({
                    ...selected,
                    base: event.target.value === "dark" ? "dark" : "light",
                  })
                }
              >
                <option value="light">Light</option>
                <option value="dark">Dark</option>
              </select>
            </label>
          </div>

          {warnings.length > 0 && (
            <div className="contrast-warning" role="status">
              <AlertIcon />
              <span>
                <strong>Hard to read: </strong>
                {warnings.map((token) => ROLES[token][0].toLowerCase()).join(", ")}. Each is marked below.
              </span>
            </div>
          )}

          <details className="token-details">
            <summary>Edit colours</summary>
          {TOKEN_GROUPS.map((group) => (
            <fieldset key={group.label} className="token-group">
              <legend>{group.label}</legend>
              <div className="token-grid">
                {group.tokens.map((token) => {
                  const [label, use, on] = ROLES[token];
                  const ratio = lowContrast(token, colours);
                  return (
                    <label key={token} className="token-field">
                      <input
                        type="color"
                        aria-label={label}
                        value={colours[token]}
                        onChange={(event) => setToken(token, event.target.value)}
                      />
                      <span>
                        {label}
                        {ratio === null ? <small>{use}</small> : (
                          <small className="token-warning">
                            {ratio.toFixed(1)}:1 on {ROLES[on!][0].toLowerCase()}, too faint
                          </small>
                        )}
                      </span>
                      <code>{colours[token]}</code>
                    </label>
                  );
                })}
              </div>
            </fieldset>
          ))}
          </details>
        </>
      ) : (
        <p className="muted small">New theme starts from the current colours.</p>
      )}

      <input
        ref={fileRef}
        type="file"
        accept="application/json,.json"
        hidden
        aria-label="Import theme file"
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) void importTheme(file);
        }}
      />
    </div>
  );
}
