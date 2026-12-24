import { api } from "../api/client";
import type { Compilation } from "../api/types";
import { shareExports, toastExported } from "./export";
import { downloadBlob, titleStem } from "./utils";

/** The compilation's one-page stage set list, as a PDF to print or share. */
export async function printSetList(
  book: Compilation,
  toast: (message: string, kind: "success" | "error") => unknown,
): Promise<void> {
  try {
    const { blob } = await api.setlistPdf(book.id);
    const name = `${titleStem(book.name) || "compilation"} set list.pdf`;
    const file = new File([blob], name, { type: "application/pdf" });
    const shared = await shareExports([file]);
    if (shared === "cancelled") return;
    if (shared === "unsupported") downloadBlob(file, name);
    toastExported(toast, `Exported ${name}`);
  } catch (failure) {
    toast(`Could not print the set list: ${(failure as Error).message}`, "error");
  }
}
