import type {
  ChordCard,
  CompilationBody,
  SetBreak,
  CompileResult,
  DriveStatus,
  EffectiveOptionsResponse,
  FileResponse,
  LibraryResponse,
  PollResponse,
  PreferencesResponse,
  RestoreBackupResponse,
  RestoreResponse,
  TokensResponse,
  TreeResponse,
  Vocabulary,
} from "./types";
import { compileRequestBody } from "../lib/compileOptions";

export class ApiError extends Error {
  status: number;

  /** On a 409 save conflict: the revision now on disk, null if it was deleted. */
  revision?: string | null;

  constructor(message: string, status = 0, revision?: string | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.revision = revision;
  }
}

/** Sent on any 401: Google wants a new sign-in. */
export const DRIVE_SIGNIN_EVENT = "chordc:drive-signin";
/** Browser build only; `detail` is the text to show while the library loads. */
export const LIBRARY_PROGRESS_EVENT = "chordc:library-progress";
/** A restore added files or compilations: whoever lists them reloads. */
export const LIBRARY_CHANGED_EVENT = "chordc:library-changed";

const noteStatus = (status: number) => {
  if (status === 401) window.dispatchEvent(new Event(DRIVE_SIGNIN_EVENT));
};

export type Send = (path: string, init: RequestInit) => Promise<Response>;

/** Set by the browser build, where Python answers in the page and needs no token. */
let transport: Send | undefined;
export function setTransport(send: Send | undefined) {
  transport = send;
}

const send: Send = (path, init) => (transport ?? fetch)(path, init);

type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
};

/**
 * Same-origin client.  The session token is read from the injected
 * `<meta name="chordc-token">` tag, or fetched from `/api/session` in dev.
 * Read routes work without a token; every write sends it.
 */
export class ApiClient {
  readonly base: string;
  private tokenPromise: Promise<string> | null = null;
  private tail: Promise<unknown> = Promise.resolve();

  constructor(base = "") {
    this.base = base.replace(/\/$/, "");
  }

  private async token(): Promise<string> {
    if (!this.tokenPromise) {
      this.tokenPromise = (async () => {
        const meta = document.querySelector<HTMLMetaElement>(
          'meta[name="chordc-token"]',
        );
        const injected = meta?.content?.trim();
        if (injected && !injected.startsWith("__")) return injected;
        const response = await fetch(this.base + "/api/session", {
          credentials: "same-origin",
        });
        if (!response.ok) throw new ApiError("cannot start a session", response.status);
        const payload = (await response.json()) as { token?: string };
        if (!payload.token) throw new ApiError("session token missing");
        return payload.token;
      })();
    }
    return this.tokenPromise;
  }

  /**
   * Writes, renames and deletes are sent one at a time, so a rename can never
   * overtake a write and leave the old file recreated behind it.
   */
  private inOrder<T>(send: () => Promise<T>): Promise<T> {
    const run = this.tail.then(send);
    this.tail = run.catch(() => undefined);
    return run;
  }

  /** Resolves once every queued write, rename and delete has finished. */
  settled = () => this.tail.then(() => undefined);

  async request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    const method = options.method || "GET";
    const headers: Record<string, string> = {};
    if (options.body !== undefined) headers["Content-Type"] = "application/json";
    if (method !== "GET" && !transport) headers["X-Chordc-Token"] = await this.token();
    const response = await send(this.base + path, {
      method,
      headers,
      signal: options.signal,
      credentials: "same-origin",
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
    if (!response.ok) {
      let message = response.statusText || `HTTP ${response.status}`;
      let revision: string | null | undefined;
      try {
        const payload = (await response.json()) as { error?: string; revision?: string | null };
        if (payload.error) message = payload.error;
        revision = payload.revision;
      } catch {
        /* not JSON */
      }
      noteStatus(response.status);
      throw new ApiError(message, response.status, revision);
    }
    return (await response.json()) as T;
  }

  async blob(path: string, options: RequestOptions = {}): Promise<{ blob: Blob; filename: string }> {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (!transport) headers["X-Chordc-Token"] = await this.token();
    const response = await send(this.base + path, {
      method: options.method || "POST",
      headers,
      credentials: "same-origin",
      signal: options.signal,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
    if (!response.ok) {
      let message = response.statusText || `HTTP ${response.status}`;
      try {
        const payload = (await response.json()) as { error?: string };
        if (payload.error) message = payload.error;
      } catch {
        /* not JSON */
      }
      noteStatus(response.status);
      throw new ApiError(message, response.status);
    }
    const disposition = response.headers.get("Content-Disposition") || "";
    const match = /filename="([^"]+)"/.exec(disposition);
    return { blob: await response.blob(), filename: match?.[1] || "download" };
  }

  // -- reads ---------------------------------------------------------
  tree = () => this.request<TreeResponse>("/api/tree");
  library = () => this.request<LibraryResponse>("/api/library");
  /** Charts playing a chord progression, with the sections it is in. */
  search = (chords: string) =>
    this.request<{ ok: boolean; matches: Record<string, string[]> }>(
      "/api/search?chords=" + encodeURIComponent(chords),
    );
  readFile = (path: string) =>
    this.request<FileResponse>("/api/file?path=" + encodeURIComponent(path));
  /** Like readFile, but omits the text when the file still has `revision`. */
  pollFile = (path: string, revision?: string) =>
    this.request<PollResponse>(
      "/api/file?path=" + encodeURIComponent(path) +
        (revision ? "&revision=" + encodeURIComponent(revision) : ""),
    );
  vocabulary = () => this.request<Vocabulary>("/api/vocabulary");
  preferences = () => this.request<PreferencesResponse>("/api/preferences");

  // -- writes --------------------------------------------------------
  compile = (source: string, options: Record<string, unknown>, signal?: AbortSignal) =>
    this.request<CompileResult>("/api/compile", {
      method: "POST",
      body: compileRequestBody(source, options),
      signal,
    });
  tokens = (source: string, signal?: AbortSignal) =>
    this.request<TokensResponse>("/api/tokens", {
      method: "POST",
      body: { source },
      signal,
    });
  /** The whole source transposed, spelled for `lines` (1-based; null is all). */
  transpose = (source: string, semitones: number, lines: number[] | null, options: Record<string, unknown>) =>
    this.request<{ source: string }>("/api/transpose", {
      method: "POST",
      body: { source, semitones, lines, options },
    });
  chordCard = (source: string, line: number, col: number, options: Record<string, unknown>) =>
    this.request<ChordCard>("/api/chord-card", {
      method: "POST",
      body: { line, col, ...compileRequestBody(source, options) },
    });
  effectiveOptions = (source: string, options: Record<string, unknown>) =>
    this.request<EffectiveOptionsResponse>("/api/effective-options", {
      method: "POST",
      body: { source, options },
    });
  /** Without `baseRevision` the file on disk is overwritten unconditionally. */
  writeFile = (
    path: string,
    source: string,
    baseRevision?: string,
    /** Drive only: also write the chart's PDF. */
    pdf?: { options: Record<string, unknown>; pdf: true },
  ) =>
    this.inOrder(() =>
      this.request<{ ok: boolean; path: string; revision: string }>("/api/file", {
        method: "POST",
        body: { path, source, baseRevision, ...pdf },
      }),
    );
  driveStatus = () => this.request<DriveStatus>("/api/drive/status");
  driveConnect = (pick = false) =>
    this.request<{ ok: boolean }>("/api/drive/connect", { method: "POST", body: { pick } });
  driveCancel = () =>
    this.request<{ ok: boolean }>("/api/drive/cancel", { method: "POST", body: {} });
  driveDisconnect = () =>
    this.request<{ ok: boolean }>("/api/drive/disconnect", { method: "POST", body: {} });
  driveCopy = (paths: string[]) =>
    this.request<{ ok: boolean; copied: string[]; failures: string[] }>("/api/drive/copy", {
      method: "POST",
      body: { paths },
    });
  savePreferences = (preferences: Record<string, unknown>) =>
    this.request<PreferencesResponse>("/api/preferences", {
      method: "PUT",
      body: { preferences },
    });
  create = (path: string, source = "", folder = false) =>
    this.request<{ ok: boolean; path: string; kind: string }>("/api/file/new", {
      method: "POST",
      body: { path, source, folder },
    });
  rename = (path: string, newPath: string) =>
    this.inOrder(() =>
      this.request<{ ok: boolean; path: string }>("/api/file/rename", {
        method: "POST",
        body: { path, newPath },
      }),
    );
  remove = (path: string) =>
    this.inOrder(() =>
      this.request<{ ok: boolean; path: string; trash_id?: string }>("/api/file", {
        method: "DELETE",
        body: { path },
      }),
    );
  /** The whole library as a zip. */
  backup = () => this.blob("/api/backup", { method: "GET" });
  restoreBackup = (zip: string) =>
    this.inOrder(() =>
      this.request<RestoreBackupResponse>("/api/backup", { method: "POST", body: { zip } }),
    );
  restore = (trashId: string) =>
    this.request<RestoreResponse>("/api/file/restore", {
      method: "POST",
      body: { trash_id: trashId },
    });
  createCompilation = (body: CompilationBody) =>
    this.inOrder(() =>
      this.request<{ ok: boolean; id: string; name: string }>("/api/compilations", {
        method: "POST",
        body,
      }),
    );
  updateCompilation = (body: {
    id: string;
    name?: string;
    add?: (string | { path: string; copy?: boolean })[];
    remove?: string[];
    /** Member paths in set order. */
    order?: string[];
    /** Replaces the dividers. */
    breaks?: SetBreak[];
  }) =>
    this.inOrder(() =>
      this.request<{ ok: boolean; id: string; name: string; added: string[]; removed: string[] }>(
        "/api/compilations",
        { method: "PUT", body },
      ),
    );
  deleteCompilation = (id: string) =>
    this.inOrder(() =>
      this.request<{ ok: boolean; compilation: CompilationBody }>("/api/compilations", {
        method: "DELETE",
        body: { id },
      }),
    );
  setlistPdf = (id: string) =>
    this.blob("/api/compilations/setlist?id=" + encodeURIComponent(id), { method: "GET" });
  /** Writes a copy of `path` and puts it in the compilation in its place. */
  copyIntoCompilation = (id: string, path: string, source: string) =>
    this.inOrder(() =>
      this.request<{ ok: boolean; path: string; revision: string }>("/api/compilations/copy", {
        method: "POST",
        body: { id, path, source },
      }),
    );
  exportFile = (
    source: string,
    options: Record<string, unknown>,
    format: string,
    filename: string,
    extra: { inline?: boolean } = {},
  ) =>
    this.blob("/api/export", {
      method: "POST",
      body: { source, options, format, filename, ...extra },
    });
  /** Several charts as one PDF; `options` styles the contents page and page numbers. */
  exportSet = (
    charts: { name: string; source: string; options: Record<string, unknown> }[],
    options: Record<string, unknown>,
    contents: boolean,
    title: string,
    /** Contents-page headings: before chart number `at`. */
    breaks: { at: number; name: string }[] = [],
  ) => this.blob("/api/export", { body: { charts, options, contents, title, breaks } });
}

export const api = new ApiClient(import.meta.env.VITE_API_BASE || "");
