/** Shapes published by the editor server. */

export type OptionValues = Record<string, unknown>;

export interface Token {
  start: number;
  end: number;
  type: string;
}

export interface TokenLine {
  line: number;
  tokens: Token[];
}

export interface TokensResponse {
  lines: TokenLine[];
}

export interface DiagnosticFix {
  title: string;
  replacement: string;
  start: number;
  end: number;
}

export interface Diagnostic {
  line: number;
  column: number;
  message: string;
  severity: "warning" | "error";
  file?: string;
  fix?: DiagnosticFix;
}

export interface SourceRow {
  page: number;
  line: number;
  top: number;
  bottom: number;
  /** Lines drawn beside this row: floating titles and key lines. */
  lines?: number[];
  bars?: number;
}

/** A drawn piece of source: its box on the page and where it was typed. */
export interface SourceSpot {
  page: number;
  line: number;
  col: number;
  length: number;
  text: string;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

export interface SheetSection {
  /** 0-based. */
  page: number;
  title: string;
  /** PDF points from the top of the page. */
  top: number;
  bottom: number;
}

export interface ChordShape {
  frets: string;
  /** The simpler chord the shape is of, when the chord itself has none. */
  of: string;
  svg: string;
}

export interface ChordInfo {
  name: string;
  notes: string[];
  bass: string;
  /** By instrument dictionary. */
  shapes: Record<string, ChordShape | null>;
  /** With capo shapes on, what the named shape really sounds. */
  sounds?: { capo: number; name: string; notes: string[] };
}

/** The chord symbols on the sheet, as boxes in PDF points, and what they are. */
export interface SheetChords {
  instrument: string;
  spots: { page: number; x: number; y: number; w: number; h: number; chord: number }[];
  chords: ChordInfo[];
}

export interface CompileResult {
  ok: boolean;
  error?: string;
  html: string;
  /** ASCII text of the same PDF; empty when compilation failed. */
  pdf_base64?: string;
  diagnostics: Diagnostic[];
  rows: SourceRow[];
  /** Bars that repeats and endings play on top of those written, per line. */
  replays?: { line: number; bars: number }[];
  spots?: SourceSpot[];
  sections?: SheetSection[];
  chords?: SheetChords;
  pages: number;
  pageSize: { width: number; height: number };
  metadata: Record<string, string>;
  duration_ms: number;
}

export interface FileEntry {
  path: string;
  name: string;
  kind: "file" | "folder";
  size?: number;
  mtime?: number;
}

export interface LibraryChart {
  path: string;
  name: string;
  title: string;
  artist: string;
  /** Front-matter `tags:`, never printed. */
  tags?: string[];
  key: string;
  capo: number | null;
  tempo?: string;
  /** Song length; null or absent when untimed. `estimated`: from tempo and bars. */
  seconds?: number | null;
  estimated?: boolean;
  pages: number;
  warnings: number;
  errors: number;
  lyrics: boolean;
  /** Lyric lines, section titles and annotations, for searching. */
  words?: string[];
  /** Unix seconds from the file mtime. */
  edited: number;
  size: number;
  folder: string;
  /** Starred in the library; absent otherwise. */
  favourite?: boolean;
  status: "clean" | "warning" | "error";
  error?: string;
  /** Only on a chart without a key that has chords. */
  guess?: { key: string; confidence: "sure" | "likely" | "unsure"; other?: string };
}

export interface LibraryFolder {
  path: string;
  name: string;
}

export type Storage = "local" | "drive";

export interface DriveStatus {
  ok: boolean;
  /** False when the server cannot offer Drive at all. */
  available: boolean;
  configured: boolean;
  configPath: string;
  connected: boolean;
  email: string;
  state: "idle" | "waiting" | "error";
  error: string;
  /** Chart paths added by the last finished pick. */
  picked: string[];
  /** Names of picked files that are not charts. */
  skipped: string[];
}

/** A set of songs by reference: a song can be in several. */
export interface Compilation {
  id: string;
  name: string;
  /** In set order. */
  charts: string[];
  /** Members that were made as a copy for this compilation. */
  copies: string[];
  /** Named dividers in running order, which is the order of `charts`. */
  breaks?: SetBreak[];
}

/** "Set 2", "Encore": shown before the song `before`, or after the last one. */
export type SetBreak = { name: string; before: string | null };

/** A compilation as deleting returns it and creating takes it. */
export type CompilationBody = { name: string; charts?: { path: string; copy?: boolean }[]; breaks?: SetBreak[] };

export interface LibraryResponse {
  ok: boolean;
  folder: string;
  storage?: Storage;
  charts: LibraryChart[];
  folders: LibraryFolder[];
  compilations: Compilation[];
  /** Set when the stored compilations cannot be read. */
  compilationsError?: string;
  recent: LibraryChart[];
  counts: {
    charts: number;
    folders: number;
    warnings: number;
    errors: number;
    lyrics: number;
  };
}

export interface TreeResponse {
  folder: string;
  storage?: Storage;
  entries: FileEntry[];
  sample: string;
}

export interface FileResponse {
  ok: boolean;
  path: string;
  revision: string;
  source: string;
}

/** `source` is left out when `unchanged`. */
export type PollResponse = Omit<FileResponse, "source"> & {
  source?: string;
  unchanged?: boolean;
};

export interface RestoredFile {
  original: string;
  path: string;
  renamed: boolean;
}

export interface RestoreResponse {
  ok: boolean;
  trash_id: string;
  restored: RestoredFile[];
  renamed: boolean;
}

export interface RestoreBackupResponse {
  ok: boolean;
  /** Charts added, and charts that were here already. */
  added: number;
  skipped: number;
  /** Added under a numbered name. */
  copies: string[];
  compilations: number;
  /** Stars added to charts. */
  favourites: number;
  failures: string[];
}

export type Provenance = "default" | "config" | "front_matter" | "override";

export interface EffectiveOption {
  value: unknown;
  provenance: Provenance;
  default: unknown;
}

export interface EffectiveOptionsResponse {
  options: Record<string, EffectiveOption>;
}

export interface Vocabulary {
  roots: string[];
  qualities: string[];
  frontMatterKeys: string[];
  navigation: string[];
  directives: string[];
  sectionWords: string[];
  palette: Record<string, string>;
}

export interface PreferencesResponse {
  ok: boolean;
  preferences: Record<string, unknown>;
  issues: Array<{ field: string; message: string }>;
  exists?: boolean;
  path: string;
}

/** `/api/chord-card`: the chord under a source position. */
export type ChordCard =
  | { ok: false }
  | {
      ok: true;
      /** 0-based columns of the chord in its line. */
      start: number;
      end: number;
      name: string;
      notes: { note: string; interval: string }[];
      bass: string | null;
      degree: { roman: string; key: string } | null;
      diagram: { label: string; svg: string; frets: string } | null;
    };
