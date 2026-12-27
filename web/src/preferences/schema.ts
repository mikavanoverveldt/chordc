/** Editor preferences: defaults and validation, shared with the server file. */

export const PREFERENCES_VERSION = 1;
export const PREFERENCES_STORAGE_KEY = "chordc.preferences.v1";

export type ThemeBase = "light" | "dark";
export type ThemeChoice = "system" | ThemeBase;
export type AutosaveMode = "off" | "draft" | "file";
export type SidebarDefault = "open" | "closed" | "remember";
export type NarrowBehaviour = "editor" | "preview" | "remember";
export type OptionDefaults = Record<string, unknown>;
export type ChartOverrides = Record<string, OptionDefaults>;

export interface Preferences {
  version: number;
  theme: ThemeChoice;
  accent: Accent;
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
  { id: "dm-sans", label: "DM Sans", stack: '"DM Sans Variable", ui-sans-serif, system-ui, sans-serif' },
  { id: "manrope", label: "Manrope", stack: '"Manrope Variable", ui-sans-serif, system-ui, sans-serif' },
] as const;

export const EDITOR_FONTS = [
  { id: "mono", label: "Monospace", stack: 'ui-monospace, "SFMono-Regular", "Cascadia Code", Menlo, Consolas, monospace' },
  { id: "sans", label: "System sans", stack: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif' },
  { id: "serif", label: "Serif", stack: 'Georgia, "Times New Roman", Times, serif' },
] as const;

export const ACCENTS = ["red", "orange", "amber", "green", "teal", "blue", "violet", "pink"] as const;
export type Accent = (typeof ACCENTS)[number];
export const SIDEBAR_DEFAULTS = ["open", "closed", "remember"] as const;
export const NARROW_BEHAVIOURS = ["editor", "preview", "remember"] as const;

export const DEFAULT_PREFERENCES: Preferences = {
  version: PREFERENCES_VERSION,
  theme: "system",
  accent: "red",
  syntaxHighlighting: true,
  autoCompile: true,
  autoCompileDelayMs: 300,
  autosave: "draft",
  autosaveDelayMs: 1500,
  splitRatio: 0.5,
  appFont: "dm-sans",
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

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function issue(field: string, message: string): PreferenceIssue {
  return { field, message };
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

  // An old custom theme becomes its light or dark base, silently; `customThemes` rides along untouched.
  const saved = raw.theme ?? "system";
  const custom = Array.isArray(raw.customThemes)
    ? raw.customThemes.find((item) => isRecord(item) && item.id === saved)
    : undefined;
  const builtin = saved === "system" || saved === "light" || saved === "dark";
  const theme = !builtin && typeof saved === "string" && custom ? (custom.base === "dark" ? "dark" : "light") : saved;
  if (theme === "system" || theme === "light" || theme === "dark") {
    prefs.theme = theme;
  } else {
    issues.push(issue("theme", `unknown theme ${JSON.stringify(theme)}; using system`));
    prefs.theme = "system";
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
    key: "accent" | "sidebarDefault" | "narrowBehaviour",
    allowed: readonly T[],
  ): T => {
    const value = raw[key] ?? DEFAULT_PREFERENCES[key];
    if (typeof value !== "string" || !allowed.includes(value as T)) {
      issues.push(issue(key, `expected one of ${allowed.join(", ")}`));
      return DEFAULT_PREFERENCES[key] as T;
    }
    return value as T;
  };
  prefs.accent = choice("accent", ACCENTS);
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

export function resolvedBase(preferences: Preferences, systemDark: boolean): ThemeBase {
  if (preferences.theme !== "system") return preferences.theme;
  return systemDark ? "dark" : "light";
}
