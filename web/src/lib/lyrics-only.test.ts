import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { api } from "../api/client";
import { downloadExport, toastExported } from "./export";
import * as utils from "./utils";

beforeEach(() => {
  // jsdom's File has no text().
  File.prototype.text = function () {
    return new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.readAsText(this);
    });
  };
  vi.spyOn(api, "exportFile").mockImplementation(async (source, _options, format) => ({
    blob: new Blob([source]),
    filename: `${source} ${format}.txt`,
  }));
  vi.stubGlobal("ClipboardItem", undefined);
});
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const run = () => downloadExport({ format: "words", source: "la la", name: "song.txt" });

test("Copy words puts the words on the clipboard and says so", async () => {
  const writeText = vi.fn(async () => {});
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  const save = vi.spyOn(utils, "downloadBlob").mockImplementation(() => {});
  await run();
  expect(writeText).toHaveBeenCalledWith("la la");
  expect(save).not.toHaveBeenCalled();
  const toast = vi.fn();
  toastExported(toast, "Exported x");
  expect(toast).toHaveBeenCalledWith("Words copied", "success");
});

test("without a clipboard the words are downloaded", async () => {
  vi.stubGlobal("navigator", {});
  const save = vi.spyOn(utils, "downloadBlob").mockImplementation(() => {});
  const { filename } = await run();
  expect(save).toHaveBeenCalledOnce();
  const toast = vi.fn();
  toastExported(toast, `Exported ${filename}`);
  expect(toast).toHaveBeenCalledWith("Exported la la words.txt", "success");
});
