import { api } from "../api/client";
import { downloadExport, toastExported } from "./export";
import { downloadBlob } from "./utils";

vi.mock("./utils", async (actual) => ({ ...(await actual<typeof import("./utils")>()), downloadBlob: vi.fn() }));

it("claims a finished export only in the browser", () => {
  const toast = vi.fn();
  toastExported(toast, "Exported a.pdf");
  expect(toast).toHaveBeenCalledWith("Exported a.pdf", "success");
  toast.mockClear();
  window.pywebview = {};
  toastExported(toast, "Exported a.pdf");
  expect(toast).not.toHaveBeenCalled();
  delete window.pywebview;
});

it("downloads when sharing is refused, and claims nothing when the share sheet is dismissed", async () => {
  vi.spyOn(api, "exportFile").mockResolvedValue({ blob: new Blob(["x"], { type: "text/plain" }), filename: "a.txt" });
  const share = vi.fn().mockRejectedValueOnce(new DOMException("", "NotAllowedError"))
    .mockRejectedValueOnce(new DOMException("", "AbortError"));
  vi.stubGlobal("matchMedia", () => ({ matches: true }));
  vi.stubGlobal("navigator", { share, canShare: () => true });
  const options = { format: "txt" as const, source: "", name: "a.txt" };
  const toast = vi.fn();

  await downloadExport(options);
  expect(downloadBlob).toHaveBeenCalledTimes(1);
  await downloadExport(options);
  toastExported(toast, "Exported a.txt");
  expect(downloadBlob).toHaveBeenCalledTimes(1);
  expect(toast).not.toHaveBeenCalled();
  vi.unstubAllGlobals();
});
