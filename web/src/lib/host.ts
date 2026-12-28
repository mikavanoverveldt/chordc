/** What the browser-only build adds to the page; unset in the desktop and server builds. */
export type BrowserHost = {
  /** Replaces `api.driveConnect`: Google's popup, then its file picker for a pick. */
  connect(pick: boolean): Promise<void>;
  cancel(): void;
  /** Drop the sign-in kept by the page (sign-out). */
  forget(): void;
  /** Whether the Google sign-in is kept in this browser after the tab closes. */
  keepSignedIn(): boolean;
  setKeepSignedIn(keep: boolean): void;
  use_drive(): Promise<void>;
  use_local(): Promise<void>;
};

/** `connect` rejects with this when the user closed Google's window. */
export class SignInCancelled extends Error {}

export let browserHost: BrowserHost | undefined;

/** Names where local charts live: `elsewhere` unless this is the browser build. */
export const localPlace = (elsewhere: string) => (browserHost ? "this browser" : elsewhere);

export function setBrowserHost(host: BrowserHost | undefined): void {
  browserHost = host;
}
