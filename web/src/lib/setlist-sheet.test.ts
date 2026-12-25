import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { printSetList } from "./setlist";
import * as utils from "./utils";

const book = { id: "b1", name: "Friday: pub", charts: ["a.txt"], copies: [] };

afterEach(() => vi.restoreAllMocks());

describe("printSetList", () => {
  it("saves the compilation's PDF under a safe name", async () => {
    const ask = vi.spyOn(api, "setlistPdf").mockResolvedValue({ blob: new Blob(["%PDF"]), filename: "set-list.pdf" });
    const save = vi.spyOn(utils, "downloadBlob").mockImplementation(() => undefined);
    const toast = vi.fn();
    await printSetList(book, toast);
    expect(ask).toHaveBeenCalledWith("b1");
    expect(save.mock.calls[0][1]).toBe("Friday- pub set list.pdf");
    expect(toast).toHaveBeenCalledWith("Exported Friday- pub set list.pdf", "success");
  });

  it("says why when it cannot", async () => {
    vi.spyOn(api, "setlistPdf").mockRejectedValue(new Error("offline"));
    const toast = vi.fn();
    await printSetList(book, toast);
    expect(toast).toHaveBeenCalledWith("Could not print the set list: offline", "error");
  });
});
