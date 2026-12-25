import { afterEach, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { copyAsText } from "./textExport";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const chart = (name: string) => async () => ({ source: "C", name, compileOptions: { transpose: 2 } });

it("copies every chart in one fenced block", async () => {
  const exported = vi.spyOn(api, "exportFile").mockImplementation(async (_s, _o, _f, filename) => ({
    blob: { type: "text/plain", text: async () => "" } as Blob,
    filename,
  }));
  vi.stubGlobal("File", class { constructor(_b: unknown, readonly name: string) {} text = async () => `${this.name}\n`; });
  const writeText = vi.fn(async () => undefined);
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  const toast = vi.fn();
  await copyAsText([chart("a.txt"), chart("b.txt")], toast);
  expect(exported.mock.calls[0].slice(1, 3)).toEqual([{ transpose: 2 }, "chat"]);
  expect(writeText).toHaveBeenCalledWith("```\na\n\n\nb\n```\n");
  expect(toast).toHaveBeenCalledWith("Copied 2 charts as text", "success");
});

it("says so when the chart cannot be written", async () => {
  vi.spyOn(api, "exportFile").mockRejectedValue(new Error("line 1: nope"));
  const writeText = vi.fn();
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  const toast = vi.fn();
  await copyAsText([chart("a.txt")], toast);
  expect(writeText).not.toHaveBeenCalled();
  expect(toast).toHaveBeenCalledWith("Could not copy: line 1: nope", "error");
});
