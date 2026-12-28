/** Compiled sheets kept for a moment, so the next or previous song is there at once. */
import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { CompileResult, OptionValues } from "../api/types";

export type LoadSheet = (source: string, optionsKey: string, signal?: AbortSignal) => Promise<CompileResult>;

/** The song on screen, both neighbours, and a few just left. */
const KEEP = 6;
/** Lets the sheet on screen get drawn first. */
const PAUSE_MS = 150;

/**
 * `api.compile`, remembered by everything the sheet is made from (text and
 * options), so an edit or a key change can never bring up an old page.
 */
export function useSheetCache(): LoadSheet {
  const [cache] = useState(() => new Map<string, Promise<CompileResult>>());
  return useCallback(
    (source: string, optionsKey: string, signal?: AbortSignal): Promise<CompileResult> => {
      const key = `${optionsKey}\n${source}`;
      const compile = () => api.compile(source, JSON.parse(optionsKey) as OptionValues, signal);
      const keep = (answer: Promise<CompileResult>) => {
        cache.delete(key); // newest last
        cache.set(key, answer);
        if (cache.size > KEEP) cache.delete(cache.keys().next().value!);
      };
      const hit = cache.get(key);
      if (hit) {
        keep(hit);
        return hit.catch(compile);
      }
      const answer = compile();
      // Kept while on its way too, so whoever asks for the same sheet joins it.
      keep(answer);
      // Failures are not remembered: the next visit tries again.
      const forget = () => {
        if (cache.get(key) === answer) cache.delete(key);
      };
      answer.then((result) => {
        if (!result.ok || signal?.aborted) forget();
      }, forget);
      return answer;
    },
    [cache],
  );
}

/**
 * Compiles `songs` one after another once `idle`. At most one request is out at
 * a time, so the song being opened never waits behind a queue of guesses.
 */
export function usePrefetch(
  idle: boolean,
  songs: string[],
  load: (path: string) => Promise<unknown>,
) {
  const wanted = JSON.stringify(songs);
  useEffect(() => {
    if (!idle) return;
    let alive = true;
    const timer = window.setTimeout(async () => {
      for (const path of JSON.parse(wanted) as string[]) {
        if (!alive) return;
        // The visit itself reports what is wrong with a song.
        await load(path).catch(() => {});
      }
    }, PAUSE_MS);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [idle, wanted, load]);
}
