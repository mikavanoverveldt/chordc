/**
 * Google sign-in (Identity Services token model) and file picker for the
 * browser build, plus switching between browser storage and Drive.  The access
 * token stays in sessionStorage unless "Keep me signed in" is on, in which case
 * it is kept in localStorage; there is no refresh token.
 */
import { DRIVE_SIGNIN_EVENT, api } from "../api/client";
import { SignInCancelled, setBrowserHost } from "../lib/host";

const CLIENT_ID = (import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined) ?? "";
/** Only needed by the picker; the app id is the Cloud project number. */
const API_KEY = (import.meta.env.VITE_GOOGLE_API_KEY as string | undefined) ?? "";
const APP_ID = (import.meta.env.VITE_GOOGLE_APP_ID as string | undefined) ?? "";
const SCOPE = "https://www.googleapis.com/auth/drive.file";
const GIS_SRC = "https://accounts.google.com/gsi/client";
const GAPI_SRC = "https://apis.google.com/js/api.js";

const TOKEN_KEY = "chordc.googleToken";
/** Whether the sign-in should outlive this browser tab. */
const KEEP_KEY = "chordc.googleKeepSignedIn";
/** The last account, so signing in again needs no account chooser. */
const EMAIL_KEY = "chordc.googleEmail";
const STORAGE_KEY = "chordc.storage";

export const googleConfigured = Boolean(CLIENT_ID);

type TokenResponse = { access_token: string; expires_in: number; scope: string; error?: string };
type Picker = { setVisible(visible: boolean): void; dispose?(): void };
type PickerData = { action: string; docs?: { id: string }[] };
type Builder = {
  addView(view: unknown): Builder;
  enableFeature(feature: string): Builder;
  setAppId(id: string): Builder;
  setDeveloperKey(key: string): Builder;
  setOAuthToken(token: string): Builder;
  setOrigin(origin: string): Builder;
  setCallback(callback: (data: PickerData) => void): Builder;
  build(): Picker;
};
type DocsView = { setMimeTypes(types: string): DocsView; setMode(mode: string): DocsView };

declare global {
  interface Window {
    google?: {
      accounts?: {
        oauth2: {
          initTokenClient(config: {
            client_id: string;
            scope: string;
            include_granted_scopes: boolean;
            callback: (response: TokenResponse) => void;
            error_callback: (error: { type: string }) => void;
          }): { requestAccessToken(override?: { login_hint?: string; prompt?: string }): void };
        };
      };
      picker?: {
        PickerBuilder: new () => Builder;
        DocsView: new (viewId: string) => DocsView;
        ViewId: { DOCS: string };
        DocsViewMode: { LIST: string };
        Feature: { MULTISELECT_ENABLED: string };
        Action: { PICKED: string; CANCEL: string; ERROR?: string };
      };
    };
    gapi?: { load(name: string, options: { callback: () => void; onerror: () => void }): void };
  }
}

// -- scripts ---------------------------------------------------------------

const scripts = new Map<string, Promise<void>>();

function loadScript(src: string): Promise<void> {
  let loading = scripts.get(src);
  if (!loading) {
    loading = new Promise<void>((resolve, reject) => {
      const script = document.createElement("script");
      script.src = src;
      script.async = true;
      script.onload = () => resolve();
      script.onerror = () => {
        script.remove();
        scripts.delete(src); // so that a later click tries again
        reject(new Error(blocked));
      };
      document.head.append(script);
    });
    scripts.set(src, loading);
  }
  return loading;
}

const blocked =
  "Google's sign-in could not be loaded. Check your connection and any ad or " +
  "script blocker, then try again.";

/** Preload both scripts, so that a click can open the popup at once. */
export async function loadGoogle(): Promise<void> {
  await Promise.all([
    loadScript(GIS_SRC),
    loadScript(GAPI_SRC).then(
      () =>
        new Promise<void>((resolve, reject) => {
          window.gapi!.load("picker", {
            callback: () => resolve(),
            onerror: () => reject(new Error(blocked)),
          });
        }),
    ),
  ]);
}

// -- the token -------------------------------------------------------------

const dropToken = () => {
  sessionStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(TOKEN_KEY);
};

/** Whether the Google sign-in is kept after the browser tab closes. */
export function keepSignedIn(): boolean {
  return localStorage.getItem(KEEP_KEY) === "1";
}

/** Use localStorage instead of sessionStorage for the sign-in, moving any present token. */
export function setKeepSignedIn(keep: boolean): void {
  if (keep === keepSignedIn()) return;
  const token = sessionStorage.getItem(TOKEN_KEY) ?? localStorage.getItem(TOKEN_KEY);
  dropToken();
  if (keep) localStorage.setItem(KEEP_KEY, "1");
  else localStorage.removeItem(KEEP_KEY);
  if (token) (keep ? localStorage : sessionStorage).setItem(TOKEN_KEY, token);
}

/** The sign-in kept for this tab/browser, or null once it has (nearly) expired. */
export function storedSession(): { access_token: string; expires_at: number } | null {
  const store = keepSignedIn() ? localStorage : sessionStorage;
  try {
    const raw = store.getItem(TOKEN_KEY);
    if (!raw) return null;
    const session = JSON.parse(raw);
    if (session && session.expires_at > Date.now() / 1000 + 60) return session;
  } catch {
    // Fall through and drop a corrupt value.
  }
  dropToken();
  return null;
}

/** Sign-out; the worker has already revoked the token. */
function forget(): void {
  dropToken();
  localStorage.removeItem(EMAIL_KEY);
}

// -- sign-in and picking ---------------------------------------------------

/** Bumped to make an older popup's or picker's answer stale. */
let attempt = 0;
let abort: (() => void) | undefined;

function cancel(): void {
  attempt += 1;
  abort?.();
  abort = undefined;
}

/** A promise that `cancel` rejects. */
function cancellable<T>(
  run: (resolve: (value: T) => void, reject: (error: Error) => void) => (() => void) | void,
): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const close = run(resolve, reject);
    abort = () => {
      close?.();
      reject(new SignInCancelled());
    };
  });
}

/** Must be called straight from a click: the popup opens before this returns. */
function requestToken(): Promise<TokenResponse> {
  return cancellable((resolve, reject) => {
    const client = window.google!.accounts!.oauth2.initTokenClient({
      client_id: CLIENT_ID,
      scope: SCOPE,
      include_granted_scopes: false,
      callback: (response) => {
        if (!response.error) return resolve(response);
        reject(
          new Error(
            response.error === "access_denied"
              ? "Google sign-in was cancelled or access was denied."
              : `Google sign-in failed (${response.error})`,
          ),
        );
      },
      error_callback: ({ type }) => {
        if (type === "popup_closed") return reject(new SignInCancelled());
        reject(
          new Error(
            type === "popup_failed_to_open"
              ? "Your browser blocked the Google sign-in window. Allow pop-ups for this site, then try again."
              : "The Google sign-in could not be completed.",
          ),
        );
      },
    });
    const hint = localStorage.getItem(EMAIL_KEY);
    client.requestAccessToken(hint ? { login_hint: hint, prompt: "" } : undefined);
  });
}

/** The ids of the files chosen in Google's picker. */
function pickFiles(token: string): Promise<string[]> {
  return cancellable((resolve, reject) => {
    const google = window.google!.picker!;
    const view = new google.DocsView(google.ViewId.DOCS)
      .setMimeTypes("text/plain")
      // drive.file gives no thumbnails of files not yet picked.
      .setMode(google.DocsViewMode.LIST);
    const close = () => {
      picker.setVisible(false);
      picker.dispose?.();
    };
    const builder = new google.PickerBuilder()
      .addView(view)
      .enableFeature(google.Feature.MULTISELECT_ENABLED)
      .setAppId(APP_ID)
      .setOAuthToken(token)
      .setOrigin(window.location.origin)
      .setCallback((data) => {
        if (data.action === google.Action.PICKED) resolve((data.docs ?? []).map((doc) => doc.id));
        else if (data.action === google.Action.CANCEL) reject(new SignInCancelled());
        else if (data.action === (google.Action.ERROR ?? "error")) {
          reject(new Error("Google's file picker failed to open."));
        } else return; // "loaded"
        close();
      });
    if (API_KEY) builder.setDeveloperKey(API_KEY);
    const picker = builder.build();
    picker.setVisible(true);
    return close;
  });
}

const post = (route: string, body: object = {}) =>
  api.request(`/api/drive/${route}`, { method: "POST", body });

async function connect(pick: boolean): Promise<void> {
  cancel();
  const run = attempt;
  const current = () => {
    if (run !== attempt) throw new SignInCancelled();
  };
  // A sign-in click always asks Google anew; a pick reuses a valid token.
  const session = pick ? storedSession() : null;
  // Not awaited yet: the popup must open while the click is still being handled.
  const begun = post("connect", { pick });
  begun.catch(() => undefined);
  try {
    if (!window.google?.accounts || (pick && !window.google.picker)) {
      void loadGoogle().catch(() => undefined);
      throw new Error(blocked);
    }
    if (pick && !APP_ID) throw new Error("Choosing files from Google Drive is not set up on this site.");
    let token = session?.access_token;
    if (!token) {
      const response = await requestToken();
      await begun;
      current();
      token = response.access_token;
      dropToken();
      // Stored only once accepted: it may be another account's, or lack the scope.
      await post("token", {
        access_token: token,
        expires_in: Number(response.expires_in),
        scope: response.scope,
      });
      (keepSignedIn() ? localStorage : sessionStorage).setItem(
        TOKEN_KEY,
        JSON.stringify({
          access_token: token,
          expires_at: Math.floor(Date.now() / 1000) + Number(response.expires_in),
        }),
      );
      const { email } = await api.driveStatus();
      if (email) localStorage.setItem(EMAIL_KEY, email);
    }
    await begun;
    current();
    if (!pick) return;
    const ids = await pickFiles(token);
    current();
    await post("picked", { ids });
  } catch (error) {
    // A newer attempt, or `cancel` from the page, owns the server's state now.
    if (run === attempt) {
      const message = error instanceof Error ? error.message : String(error);
      await (error instanceof SignInCancelled ? post("cancel") : post("fail", { message })).catch(
        () => undefined,
      );
    }
    throw error;
  }
}

// -- switching storage -----------------------------------------------------

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** Asked like the desktop app does: would leaving now lose work? Flushes drafts. */
function wouldLose(): boolean {
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  return event.defaultPrevented;
}

/** Let saves finish (or ask). True once the page may reload; the browser will not ask again. */
export async function readyToReload(): Promise<boolean> {
  const stored = await api.preferences().catch(() => null);
  await api.settled();
  // Autosaves and drafts are due within the delay; Drive PDFs take a few seconds more.
  const until = Date.now() + (Number(stored?.preferences.autosaveDelayMs) || 1500) + 5000;
  while (wouldLose() && Date.now() < until) await sleep(200);
  if (!wouldLose()) return true;
  if (!window.confirm("There are unsaved changes that will be lost.\n\nContinue anyway?")) {
    return false;
  }
  // Already asked, so the browser must not ask again.
  window.addEventListener("beforeunload", (event) => event.stopImmediatePropagation(), {
    capture: true,
    once: true,
  });
  return true;
}

let switching = false;

/** Let saves finish (or ask), remember the choice, and start again. */
async function switchTo(storage: "local" | "drive"): Promise<void> {
  if (switching || (localStorage.getItem(STORAGE_KEY) ?? "local") === storage) return;
  switching = true;
  document.body.inert = true;
  let leaving = false;
  try {
    if (!(await readyToReload())) return;
    localStorage.setItem(STORAGE_KEY, storage);
    // The open chart belongs to the library being left; arrive at the other one's home.
    window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}#/home`);
    leaving = true;
    window.location.reload();
  } finally {
    if (!leaving) {
      switching = false;
      document.body.inert = false;
    }
  }
}

/** Register with the shared UI, and fetch Google's scripts ahead of any click. */
export function installGoogle(): void {
  setBrowserHost({
    connect,
    cancel,
    forget,
    keepSignedIn,
    setKeepSignedIn,
    use_drive: () => switchTo("drive"),
    use_local: () => switchTo("local"),
  });
  // Google refused the token: the next pick must ask for a new one.
  window.addEventListener(DRIVE_SIGNIN_EVENT, dropToken);
  if (googleConfigured) void loadGoogle().catch(() => undefined);
}
