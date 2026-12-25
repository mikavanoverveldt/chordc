import { act, renderHook } from "@testing-library/react";
import type { MockInstance } from "vitest";
import { api } from "../api/client";
import type { CompileResult } from "../api/types";
import { useSong } from "./useSong";

const tabs: Array<{ path: string; source: string }> = [];
const preferences = { chartDefaults: {}, chartOverrides: {} };
vi.mock("../app/store", () => ({ useEditor: () => ({ tabs, preferences }) }));

const result = (key: string) =>
  ({ ok: true, pdf_base64: btoa(key), metadata: { sheet_key: key } }) as unknown as CompileResult;
/** Past the pause before prefetching, and whatever that starts. */
const settle = async () => {
  // Twice: the prefetch is only scheduled once React has shown the first answer.
  for (let pass = 0; pass < 2; pass += 1) await act(() => vi.advanceTimersByTimeAsync(500));
};

let files: Record<string, string>;
let shifts: Record<string, number>;
let compile: MockInstance<typeof api.compile>;
const sent = () => compile.mock.calls.map(([source, options]) => [source, options.transpose ?? 0]);

beforeEach(() => {
  vi.useFakeTimers();
  files = { a: "A", b: "B", c: "C" };
  shifts = {};
  vi.spyOn(api, "readFile").mockImplementation(async (path) => ({
    ok: true,
    path,
    revision: "1",
    source: files[path],
  }));
  compile = vi.spyOn(api, "compile").mockImplementation(async (source) => result(source));
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const mount = () =>
  renderHook((props) => useSong(props.path, 0, undefined, { around: props.around, shifts }), {
    initialProps: { path: "b", around: ["c", "a"] },
  });

it("readies the next then the previous song, each in its own key", async () => {
  shifts = { a: -2 };
  const { result: song, rerender } = mount();
  await settle();
  expect(sent()).toEqual([["B", 0], ["C", 0], ["A", -2]]);

  rerender({ path: "c", around: ["b"] });
  await settle();
  expect(song.current).toMatchObject({ current: true, key: "C" });
  expect(compile).toHaveBeenCalledTimes(3);
});

it("compiles again when a neighbour was changed meanwhile", async () => {
  const { result: song, rerender } = mount();
  await settle();
  files.c = "C edited";
  rerender({ path: "c", around: ["b"] });
  await settle();
  expect(song.current).toMatchObject({ current: true, key: "C edited" });
  expect(compile).toHaveBeenCalledTimes(4);
});

it("waits for a prefetch already under way, and retries one that failed", async () => {
  let fail!: (reason: Error) => void;
  const { result: song, rerender } = mount();
  compile.mockImplementation((source) =>
    source === "C"
      ? new Promise((_, reject) => (fail = reject))
      : Promise.resolve(result(source)),
  );
  await settle();
  rerender({ path: "c", around: [] });
  await settle();
  expect(sent()).toEqual([["B", 0], ["C", 0]]);

  compile.mockImplementation(async (source) => result(source));
  await act(async () => fail(new Error("server restarted")));
  await settle();
  expect(song.current).toMatchObject({ current: true, key: "C", error: null });
});
