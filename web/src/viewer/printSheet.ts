/**
 * Print the sheet as shown: every page of the compiled PDF drawn at 300 dpi on
 * a page of the PDF's own size. A PDF in a frame is not an option: the server's
 * content-security policy blocks blob frames and plugins, and the desktop
 * window prints frames unreliably.
 */
import type { PDFDocumentProxy } from "pdfjs-dist";
import { drawPage } from "../preview/sheet";

export const removePrintSheet = () => document.querySelector(".print-sheet")?.remove();

export async function printSheet(doc: PDFDocumentProxy) {
  const sheet = document.createElement("div");
  sheet.className = "print-sheet";
  const style = document.createElement("style");
  sheet.append(style);
  for (let number = 1; number <= doc.numPages; number += 1) {
    const { width, height } = (await doc.getPage(number)).getViewport({ scale: 1 });
    if (number === 1) style.textContent = `@page { size: ${width}pt ${height}pt; margin: 0 }`;
    const page = document.createElement("div");
    page.style.cssText = `width:${width}pt;height:${height}pt`;
    page.append(await drawPage(doc, number, 300 / 72));
    sheet.append(page);
  }
  removePrintSheet();
  document.body.append(sheet);
  window.addEventListener("afterprint", () => sheet.remove(), { once: true });
  window.print();
}
