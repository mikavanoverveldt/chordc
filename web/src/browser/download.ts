/** Fetches Drive files side by side, for the Python cache (which cannot). */

const AT_ONCE = 6;

/**
 * Best effort: whatever is not passed to `keep` Python fetches itself, and
 * reports. So a refused sign-in or lasting trouble just stops this.
 */
export async function download(
  urls: string[],
  token: string,
  keep: (bytes: Uint8Array) => void,
  onProgress: (done: number, total: number) => void,
  delays = [500, 1000, 2000],
) {
  let next = 0;
  let done = 0;
  let stopped = false;

  /** True when the server or the network may do better in a moment. */
  const attempt = async (url: string) => {
    try {
      const response = await fetch(url, {
        headers: { Authorization: `Bearer ${token}` },
        signal: AbortSignal.timeout(20_000),
      });
      if (response.ok) {
        keep(new Uint8Array(await response.arrayBuffer()));
        onProgress(++done, urls.length);
      } else if (response.status === 401) {
        stopped = true;
      } else if (response.status === 403) {
        return /"(userR|r)ateLimitExceeded"/.test(await response.text());
      } else {
        return response.status === 429 || response.status >= 500;
      }
      return false;
    } catch {
      return true;
    }
  };

  const lane = async () => {
    while (!stopped && next < urls.length) {
      const url = urls[next++];
      for (let tries = 0; !stopped && (await attempt(url)); tries++) {
        if (tries === delays.length) stopped = true;
        else await new Promise((resolve) => setTimeout(resolve, delays[tries]));
      }
    }
  };

  onProgress(0, urls.length);
  await Promise.all(Array.from({ length: AT_ONCE }, lane));
}
