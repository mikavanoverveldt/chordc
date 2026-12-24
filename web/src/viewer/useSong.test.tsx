import { act, renderHook } from "@testing-library/react";
import type { MockInstance } from "vitest";
import { api } from "../api/client";
import type { CompileResult } from "../api/types";
import { useSong, wrapShift } from "./useSong";

let tabs: Array<{ path: string; source: string }> = [];
const preferences = {
  chartDefaults: { font_size: "S", title: "Default", transpose: 1 },
  chartOverrides: { "a.txt": { transpose: 2 } },
};
vi.mock("../app/store", () => ({ useEditor: () => ({ tabs, preferences }) }));

const result = (key: string) =>
  ({ ok: true, pdf_base64: btoa(key), metadata: { sheet_key: key } }) as unknown as CompileResult;
const pass = () => act(async () => {});

let answers: Array<(value: CompileResult) => void>;
let compile: MockInstance<typeof api.compile>;

beforeEach(() => {
  tabs = [];
  answers = [];
  vi.spyOn(api, "readFile").mockImplementation(async (path) => ({
    ok: true,
    path,
    revision: "1",
    source: "---\ntitle: Own\nkey: G\n---\nG",
  }));
  compile = vi
    .spyOn(api, "compile")
    .mockImplementation(() => new Promise((resolve) => answers.push(resolve)));
});
afterEach(() => vi.restoreAllMocks());

const mount = (path: string, shift = 0) =>
  renderHook((props) => useSong(props.path, props.shift), { initialProps: { path, shift } });

it("merges defaults and saved overrides as the editor does, then adds the shift", async () => {
  const { result: song } = mount("a.txt", 3);
  await pass();
  // front matter owns the title; the override beats the default transpose
  expect(song.current.compileOptions).toEqual({ font_size: "S", transpose: 5 });
  expect(compile.mock.calls[0][1]).toEqual({ font_size: "S", transpose: 5 });
});

it("prefers the open tab's unsaved text", async () => {
  tabs = [{ path: "a.txt", source: "unsaved" }];
  const { result: song } = mount("a.txt");
  await pass();
  expect(song.current.source).toBe("unsaved");
  expect(api.readFile).not.toHaveBeenCalled();
});

it("keeps the old page while shifting and drops late answers", async () => {
  const { result: song, rerender } = mount("a.txt");
  await pass();
  await act(async () => answers[0](result("A")));
  rerender({ path: "a.txt", shift: 1 });
  expect(song.current).toMatchObject({ status: "ready", key: "A" });
  rerender({ path: "a.txt", shift: 2 });
  await act(async () => answers[2](result("B")));
  await act(async () => answers[1](result("late")));
  expect(song.current.key).toBe("B");

  rerender({ path: "b.txt", shift: 0 });
  expect(song.current).toMatchObject({ status: "loading", key: "", pdf: null });
  await pass();
  rerender({ path: "c.txt", shift: 0 });
  await act(async () => answers[3](result("late")));
  expect(song.current.status).toBe("loading");
});

it("is current only when the page matches the text and options shown", async () => {
  const { result: song, rerender } = mount("a.txt");
  await pass();
  await act(async () => answers[0](result("A")));
  expect(song.current.current).toBe(true);
  rerender({ path: "a.txt", shift: 1 });
  expect(song.current).toMatchObject({ status: "ready", current: false });
  await act(async () => answers[1](result("B")));
  expect(song.current.current).toBe(true);
  // A -> B -> A before B compiled: A's page is there but its text is not yet.
  rerender({ path: "b.txt", shift: 0 });
  rerender({ path: "a.txt", shift: 1 });
  expect(song.current).toMatchObject({ source: "", current: false });
  await pass();
});

it("re-reads the file on window focus, keeping the page", async () => {
  const poll = vi.spyOn(api, "pollFile");
  const { result: song } = mount("a.txt");
  await pass();
  await act(async () => answers[0](result("A")));
  const focus = () => act(async () => void window.dispatchEvent(new Event("focus")));

  poll.mockResolvedValueOnce({ ok: true, path: "a.txt", revision: "1", unchanged: true });
  await focus();
  expect(poll).toHaveBeenLastCalledWith("a.txt", "1");
  poll.mockRejectedValueOnce(new Error("gone"));
  await focus();
  expect(compile).toHaveBeenCalledTimes(1);
  expect(song.current).toMatchObject({ status: "ready", current: true, key: "A" });

  poll.mockResolvedValueOnce({ ok: true, path: "a.txt", revision: "2", source: "D" });
  await focus();
  expect(song.current).toMatchObject({ source: "D", status: "ready", current: false, key: "A" });
  expect(compile).toHaveBeenCalledTimes(2);
});

it("wraps the shift at an octave", () => {
  expect([11, 12, 13, -11, -12, -13].map(wrapShift)).toEqual([11, 0, 1, -11, 0, -1]);
});
