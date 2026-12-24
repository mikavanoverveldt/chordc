/** Editor preferences: defaults and validation, shared with the server file. */

export const PREFERENCES_VERSION = 1;
export const PREFERENCES_STORAGE_KEY = "chordc.preferences.v1";

export const THEME_TOKENS = [
  "--bg",
  "--surface",
  "--surface-2",
  "--border",
  "--text",
  "--text-muted",
  "--accent",
  "--accent-text",
  "--danger",
  "--warning",
  "--success",
  "--editor-bg",
  "--editor-gutter",
  "--editor-selection",
  "--preview-backdrop",
  "--syn-chord",
  "--syn-section",
  "--syn-comment",
  "--syn-annotation",
  "--syn-frontmatter",
  "--syn-repeat",
  "--syn-marker",
] as const;

export type ThemeToken = (typeof THEME_TOKENS)[number];
export type ThemeBase = "light" | "dark";
export interface CustomTheme {
  id: string;
  name: string;
  base: ThemeBase;
  tokens: Partial<Record<ThemeToken, string>>;
  [key: string]: unknown;
}

export type AutosaveMode = "off" | "draft" | "file";
export type SidebarDefault = "open" | "closed" | "remember";
export type NarrowBehaviour = "editor" | "preview" | "remember";
export type OptionDefaults = Record<string, unknown>;
export type ChartOverrides = Record<string, OptionDefaults>;

export interface Preferences {
  version: number;
  theme: string;
  customThemes: CustomTheme[];
  syntaxHighlighting: boolean;
  autoCompile: boolean;
  autoCompileDelayMs: number;
  autosave: AutosaveMode;
  autosaveDelayMs: number;
  splitRatio: number;
  appFont: string;
  editorFont: string;
  editorFontSize: number;
  reduceMotion: boolean;
  /** Hide the YAML front-matter block in the source pane. */
  hideFrontMatter: boolean;
  /** In a Google Drive library, keep a PDF next to each chart. */
  drivePdf: boolean;
  sidebarDefault: SidebarDefault;
  narrowBehaviour: NarrowBehaviour;
  /** Sparse chart-option defaults for charts without an override. */
  chartDefaults: OptionDefaults;
  /** Folder-relative POSIX chart path -> sparse option overrides. */
  chartOverrides: ChartOverrides;
  [key: string]: unknown;
}

export interface PreferenceIssue {
  field: string;
  message: string;
}

export const APP_FONTS = [
  { id: "system", label: "System UI", stack: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif' },
  { id: "serif", label: "Serif", stack: 'Georgia, "Times New Roman", Times, serif' },
  { id: "mono", label: "Monospace", stack: 'ui-monospace, "SFMono-Regular", "Cascadia Code", Menlo, Consolas, monospace' },
] as const;

export const EDITOR_FONTS = [
  { id: "mono", label: "Monospace", stack: 'ui-monospace, "SFMono-Regular", "Cascadia Code", Menlo, Consolas, monospace' },
  { id: "sans", label: "System sans", stack: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif' },
  { id: "serif", label: "Serif", stack: 'Georgia, "Times New Roman", Times, serif' },
] as const;

export const SIDEBAR_DEFAULTS = ["open", "closed", "remember"] as const;
export const NARROW_BEHAVIOURS = ["editor", "preview", "remember"] as const;

export const DEFAULT_PREFERENCES: Preferences = {
  version: PREFERENCES_VERSION,
  theme: "system",
  customThemes: [],
  syntaxHighlighting: true,
  autoCompile: true,
  autoCompileDelayMs: 300,
  autosave: "draft",
  autosaveDelayMs: 1500,
  splitRatio: 0.5,
  appFont: "mono",
  editorFont: "mono",
  editorFontSize: 14,
  reduceMotion: false,
  hideFrontMatter: false,
  drivePdf: true,
  sidebarDefault: "remember",
  narrowBehaviour: "remember",
  chartDefaults: {},
  chartOverrides: {},
};

/** Built-in theme token values (kept in sync with styles.css). */
export const BUILTIN_THEME_TOKENS: Record<ThemeBase, Record<ThemeToken, string>> = {
  light: {
    "--bg": "#f3f1ec",
    "--surface": "#fbfaf7",
    "--surface-2": "#f0ede6",
    "--border": "#ddd8ce",
    "--text": "#22252b",
    "--text-muted": "#666d79",
    "--accent": "#b3261e",
    "--accent-text": "#ffffff",
    "--danger": "#b3261e",
    "--warning": "#946200",
    "--success": "#2f7d4a",
    "--editor-bg": "#ffffff",
    "--editor-gutter": "#f7f5f0",
    "--editor-selection": "#cfe2fb",
    "--preview-backdrop": "#e7e2d8",
    "--syn-chord": "#22252b",
    "--syn-section": "#b3261e",
    "--syn-comment": "#666d79",
    "--syn-annotation": "#666d79",
    "--syn-frontmatter": "#666d79",
    "--syn-repeat": "#946200",
    "--syn-marker": "#b3261e",
  },
  dark: {
    "--bg": "#16181d",
    "--surface": "#1d2027",
    "--surface-2": "#242831",
    "--border": "#333944",
    "--text": "#e8e6e0",
    "--text-muted": "#8d95a3",
    "--accent": "#ef6b5e",
    "--accent-text": "#1b1210",
    "--danger": "#f2776c",
    "--warning": "#efbf5a",
    "--success": "#71c690",
    "--editor-bg": "#1d2027",
    "--editor-gutter": "#1a1d23",
    "--editor-selection": "#28456e",
    "--preview-backdrop": "#101216",
    "--syn-chord": "#e8e6e0",
    "--syn-section": "#ef6b5e",
    "--syn-comment": "#8d95a3",
    "--syn-annotation": "#8d95a3",
    "--syn-frontmatter": "#8d95a3",
    "--syn-repeat": "#efbf5a",
    "--syn-marker": "#ef6b5e",
  },
};

const HEX_RE = /^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/;
const THEME_ID_RE = /^[a-z0-9][a-z0-9-]{0,63}$/;
const DEFAULT_CUSTOM_THEMES: CustomTheme[] = [];

const BUILTIN_THEMES = new Set(["system", "light", "dark"]);

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function isHexColour(value: unknown): value is string {
  return typeof value === "string" && HEX_RE.test(value);
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function issue(field: string, message: string): PreferenceIssue {
  return { field, message };
}

function normaliseTheme(
  raw: unknown,
  index: number,
  issues: PreferenceIssue[],
): CustomTheme | null {
  if (!isRecord(raw)) {
    issues.push(issue(`customThemes[${index}]`, "theme must be an object"));
    return null;
  }
  const id = raw.id;
  const name = raw.name;
  const base = raw.base ?? "light";
  const tokens = raw.tokens ?? {};
  if (typeof id !== "string" || !THEME_ID_RE.test(id) || BUILTIN_THEMES.has(id)) {
    issues.push(issue(`customThemes[${index}].id`, "invalid or reserved theme id"));
    return null;
  }
  if (typeof name !== "string" || !name.trim()) {
    issues.push(issue(`customThemes[${index}].name`, "theme needs a name"));
    return null;
  }
  if (base !== "light" && base !== "dark") {
    issues.push(issue(`customThemes[${index}].base`, "base must be light or dark"));
  }
  if (!isRecord(tokens)) {
    issues.push(issue(`customThemes[${index}].tokens`, "tokens must be an object"));
  }
  const clean: Partial<Record<ThemeToken, string>> = {};
  if (isRecord(tokens)) {
    for (const token of THEME_TOKENS) {
      const value = tokens[token];
      if (value === undefined) continue;
      if (isHexColour(value)) clean[token] = value;
      else
        issues.push(
          issue(`customThemes[${index}].tokens.${token}`, "expected a hex colour"),
        );
    }
  }
  const theme = clone(raw) as CustomTheme;
  theme.id = id;
  theme.name = name.trim().slice(0, 80);
  theme.base = base === "dark" ? "dark" : "light";
  theme.tokens = clean;
  return theme;
}

export function normalizePreferences(raw: unknown): {
  preferences: Preferences;
  issues: PreferenceIssue[];
} {
  if (!isRecord(raw)) {
    return {
      preferences: clone(DEFAULT_PREFERENCES),
      issues: [issue("", "preferences must be a JSON object")],
    };
  }
  const issues: PreferenceIssue[] = [];
  const prefs = clone(raw) as unknown as Preferences;

  const version = raw.version;
  prefs.version =
    typeof version === "number" && Number.isInteger(version)
      ? version
      : PREFERENCES_VERSION;
  if (version !== undefined && prefs.version !== version) {
    issues.push(issue("version", "version must be an integer"));
  }

  const rawThemes = raw.customThemes ?? clone(DEFAULT_CUSTOM_THEMES);
  if (!Array.isArray(rawThemes)) {
    issues.push(issue("customThemes", "customThemes must be a list"));
  }
  const themes: CustomTheme[] = [];
  const ids = new Set<string>();
  for (const [index, item] of (Array.isArray(rawThemes)
    ? rawThemes
    : clone(DEFAULT_CUSTOM_THEMES)
  ).entries()) {
    const theme = normaliseTheme(item, index, issues);
    if (!theme) continue;
    if (ids.has(theme.id)) {
      issues.push(issue(`customThemes[${index}].id`, "duplicate theme id"));
      continue;
    }
    ids.add(theme.id);
    themes.push(theme);
  }
  prefs.customThemes = themes;

  const theme = raw.theme ?? "system";
  if (typeof theme !== "string") {
    issues.push(issue("theme", "theme must be a string"));
    prefs.theme = "system";
  } else if (!BUILTIN_THEMES.has(theme) && !ids.has(theme)) {
    issues.push(issue("theme", `unknown theme ${JSON.stringify(theme)}; using system`));
    prefs.theme = "system";
  } else {
    prefs.theme = theme;
  }

  for (const key of ["syntaxHighlighting", "autoCompile", "hideFrontMatter", "drivePdf"] as const) {
    const value = raw[key] ?? DEFAULT_PREFERENCES[key];
    if (typeof value !== "boolean") {
      issues.push(issue(key, "expected true or false"));
      prefs[key] = DEFAULT_PREFERENCES[key];
    } else {
      prefs[key] = value;
    }
  }

  const bounded = (key: "autoCompileDelayMs" | "autosaveDelayMs", low: number, high: number) => {
    const value = raw[key] ?? DEFAULT_PREFERENCES[key];
    if (typeof value !== "number" || !Number.isFinite(value)) {
      issues.push(issue(key, "expected a number"));
      return DEFAULT_PREFERENCES[key];
    }
    if (value < low || value > high) {
      issues.push(issue(key, `clamped to ${low}..${high}`));
      return Math.max(low, Math.min(high, Math.round(value)));
    }
    return Math.round(value);
  };
  prefs.autoCompileDelayMs = bounded("autoCompileDelayMs", 100, 2000);
  prefs.autosaveDelayMs = bounded("autosaveDelayMs", 300, 10000);

  const autosave = raw.autosave ?? "draft";
  if (autosave !== "off" && autosave !== "draft" && autosave !== "file") {
    issues.push(issue("autosave", "autosave must be off, draft or file"));
    prefs.autosave = "draft";
  } else {
    prefs.autosave = autosave;
  }

  const ratio = raw.splitRatio ?? 0.5;
  if (typeof ratio !== "number" || !Number.isFinite(ratio)) {
    issues.push(issue("splitRatio", "expected a number"));
    prefs.splitRatio = 0.5;
  } else if (ratio < 0.2 || ratio > 0.8) {
    issues.push(issue("splitRatio", "clamped to 0.2..0.8"));
    prefs.splitRatio = Math.max(0.2, Math.min(0.8, ratio));
  } else {
    prefs.splitRatio = ratio;
  }

  const fontChoice = (key: "appFont" | "editorFont", allowed: readonly { id: string }[]) => {
    const value = raw[key] ?? DEFAULT_PREFERENCES[key];
    if (typeof value !== "string" || !allowed.some((font) => font.id === value)) {
      issues.push(issue(key, "unknown font choice"));
      return DEFAULT_PREFERENCES[key];
    }
    return value;
  };
  prefs.appFont = fontChoice("appFont", APP_FONTS);
  prefs.editorFont = fontChoice("editorFont", EDITOR_FONTS);

  const editorFontSize = raw.editorFontSize ?? DEFAULT_PREFERENCES.editorFontSize;
  if (
    typeof editorFontSize !== "number" ||
    !Number.isFinite(editorFontSize) ||
    editorFontSize < 10 ||
    editorFontSize > 24
  ) {
    issues.push(issue("editorFontSize", "editor font size must be 10..24"));
    prefs.editorFontSize = DEFAULT_PREFERENCES.editorFontSize;
  } else {
    prefs.editorFontSize = Math.round(editorFontSize);
  }

  for (const key of ["reduceMotion"] as const) {
    const value = raw[key] ?? DEFAULT_PREFERENCES[key];
    if (typeof value !== "boolean") {
      issues.push(issue(key, "expected true or false"));
      prefs[key] = DEFAULT_PREFERENCES[key];
    } else {
      prefs[key] = value;
    }
  }

  const choice = <T extends string>(
    key: "sidebarDefault" | "narrowBehaviour",
    allowed: readonly T[],
  ): T => {
    const value = raw[key] ?? DEFAULT_PREFERENCES[key];
    if (typeof value !== "string" || !allowed.includes(value as T)) {
      issues.push(issue(key, `expected one of ${allowed.join(", ")}`));
      return DEFAULT_PREFERENCES[key] as T;
    }
    return value as T;
  };
  prefs.sidebarDefault = choice("sidebarDefault", SIDEBAR_DEFAULTS);
  prefs.narrowBehaviour = choice("narrowBehaviour", NARROW_BEHAVIOURS);

  const sparse = (value: unknown): OptionDefaults => {
    if (!isRecord(value)) return {};
    const out: OptionDefaults = {};
    for (const [name, item] of Object.entries(value)) {
      if (item === null || item === undefined) continue;
      out[name] = item;
    }
    return out;
  };

  const rawChartDefaults = raw.chartDefaults;
  if (rawChartDefaults !== undefined && !isRecord(rawChartDefaults)) {
    issues.push(issue("chartDefaults", "chartDefaults must be an object"));
  }
  prefs.chartDefaults = sparse(rawChartDefaults);

  const rawOverrides = raw.chartOverrides;
  if (rawOverrides !== undefined && !isRecord(rawOverrides)) {
    issues.push(issue("chartOverrides", "chartOverrides must be an object"));
  }
  const chartOverrides: ChartOverrides = {};
  if (isRecord(rawOverrides)) {
    for (const [path, value] of Object.entries(rawOverrides)) {
      const posix = path.replace(/\\/g, "/");
      if (posix.startsWith("/")) {
        issues.push(issue(`chartOverrides.${path}`, "chart path must stay inside the folder"));
        continue;
      }
      const normalised = posix.replace(/^\.\//, "");
      if (!normalised || normalised.split("/").includes("..")) {
        issues.push(issue(`chartOverrides.${path}`, "chart path must stay inside the folder"));
        continue;
      }
      chartOverrides[normalised] = sparse(value);
    }
  }
  prefs.chartOverrides = chartOverrides;

  return { preferences: prefs, issues };
}

export function clonePreferences(preferences: Preferences): Preferences {
  return clone(preferences);
}

export function mergePreferences(
  current: Preferences,
  patch: Partial<Preferences>,
): Preferences {
  return normalizePreferences({ ...current, ...patch }).preferences;
}

export function customThemeById(
  preferences: Preferences,
  id: string,
): CustomTheme | undefined {
  return preferences.customThemes.find((theme) => theme.id === id);
}

export function resolvedBase(preferences: Preferences, systemDark: boolean): ThemeBase {
  const theme = preferences.theme;
  if (theme === "dark") return "dark";
  if (theme === "light") return "light";
  if (theme === "system") return systemDark ? "dark" : "light";
  return customThemeById(preferences, theme)?.base ?? (systemDark ? "dark" : "light");
}

export function resolvedTokens(
  preferences: Preferences,
  systemDark: boolean,
): Record<ThemeToken, string> {
  const base = resolvedBase(preferences, systemDark);
  const tokens = { ...BUILTIN_THEME_TOKENS[base] };
  const custom = customThemeById(preferences, preferences.theme);
  if (custom) {
    for (const token of THEME_TOKENS) {
      if (custom.tokens[token]) tokens[token] = custom.tokens[token] as string;
    }
  }
  return tokens;
}

// -- contrast ---------------------------------------------------------

export function hexToRgb(hex: string): [number, number, number] | null {
  if (!isHexColour(hex)) return null;
  let value = hex.slice(1);
  if (value.length === 3) value = value.split("").map((ch) => ch + ch).join("");
  return [
    parseInt(value.slice(0, 2), 16),
    parseInt(value.slice(2, 4), 16),
    parseInt(value.slice(4, 6), 16),
  ];
}

export function relativeLuminance(hex: string): number | null {
  const rgb = hexToRgb(hex);
  if (!rgb) return null;
  const [r, g, b] = rgb.map((channel) => {
    const c = channel / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrastRatio(foreground: string, background: string): number | null {
  const fg = relativeLuminance(foreground);
  const bg = relativeLuminance(background);
  if (fg === null || bg === null) return null;
  const light = Math.max(fg, bg);
  const dark = Math.min(fg, bg);
  return (light + 0.05) / (dark + 0.05);
}

export function contrastIssues(
  tokens: Partial<Record<ThemeToken, string>>,
  base: ThemeBase,
): PreferenceIssue[] {
  const full = { ...BUILTIN_THEME_TOKENS[base], ...tokens };
  const issues: PreferenceIssue[] = [];
  const pairs: Array<[ThemeToken, ThemeToken, string]> = [
    ["--text", "--bg", "Body text on background"],
    ["--text", "--surface", "Text on surface"],
    ["--text-muted", "--surface", "Muted text on surface"],
    ["--accent-text", "--accent", "Accent button text"],
    ["--syn-chord", "--editor-bg", "Chord syntax on editor"],
    ["--syn-comment", "--editor-bg", "Comment syntax on editor"],
  ];
  for (const [fg, bg, label] of pairs) {
    const ratio = contrastRatio(full[fg], full[bg]);
    if (ratio !== null && ratio < 4.5) {
      issues.push(issue(label, `${ratio.toFixed(2)}:1 is below 4.5:1`));
    }
  }
  return issues;
}
