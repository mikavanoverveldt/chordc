import { afterEach, describe, expect, it, vi } from "vitest";
import { download } from "./download";

const urls = Array.from({ length: 20 }, (_, i) => `https://drive.test/${i}`);
const NO_WAIT = [0, 0, 0];

function serve(answer: (url: string) => Response | Promise<Response>) {
  const fake = vi.fn(async (url: string, _init: RequestInit) => answer(url));
  vi.stubGlobal("fetch", fake);
  return fake;
}

const run = async () => {
  const kept: string[] = [];
  const progress: number[] = [];
  await download(urls, "secret", (bytes) => kept.push(new TextDecoder().decode(bytes)),
    (done) => progress.push(done), NO_WAIT);
  return { kept, progress };
};

afterEach(() => vi.unstubAllGlobals());

describe("download", () => {
  it("fetches several files at once, not one by one, but no more than six", async () => {
    let now = 0;
    let peak = 0;
    const fake = serve(async (url) => {
      peak = Math.max(peak, ++now);
      await new Promise((resolve) => setTimeout(resolve, 5));
      now -= 1;
      return new Response(url);
    });
    const { kept, progress } = await run();
    expect(peak).toBe(6);
    expect(kept.sort()).toEqual([...urls].sort());
    expect(progress).toEqual([...Array(21).keys()]);
    expect(fake.mock.calls[0][1].headers).toEqual({ Authorization: "Bearer secret" });
  });

  it("goes on past a missing file", async () => {
    serve((url) => new Response(url, { status: url.endsWith("/3") ? 404 : 200 }));
    const { kept } = await run();
    expect(kept).toHaveLength(19);
  });

  it("retries after a rate limit", async () => {
    let first = true;
    serve((url) => {
      if (!first) return new Response(url);
      first = false;
      return new Response('{"error":{"errors":[{"reason":"userRateLimitExceeded"}]}}', { status: 403 });
    });
    expect((await run()).kept).toHaveLength(20);
  });

  it.each([401, 429])("stops asking after %i that stays", async (status) => {
    const fake = serve(() => new Response("", { status }));
    expect((await run()).kept).toEqual([]);
    expect(fake.mock.calls.length).toBeLessThanOrEqual(6 * 4);
    expect(new Set(fake.mock.calls.map(([url]) => url)).size).toBeLessThanOrEqual(6);
  });

  it("gives up quietly when offline", async () => {
    serve(() => Promise.reject(new TypeError("Failed to fetch")));
    await expect(run()).resolves.toMatchObject({ kept: [] });
  });
});
