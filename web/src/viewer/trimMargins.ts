/** "Trim margins": the part of the paper with something on it, the same for every page of a song. */
import { useEffect, useState } from "react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { drawPage } from "../preview/sheet";

/** In the PDF's points, from the top left of the page. */
export type Box = { x: number; y: number; width: number; height: number };

/** Paper left around the outermost ink. */
const PAD = 6;

/** The box around every pixel unlike the top left one (the paper), over all pages; null if blank. */
export function contentBox(pages: Pick<ImageData, "data" | "width" | "height">[]): Box | null {
  let left = Infinity, top = Infinity, right = 0, bottom = 0;
  for (const { data, width } of pages) {
    for (let at = 0; at < data.length; at += 4) {
      if (
        Math.abs(data[at] - data[0]) + Math.abs(data[at + 1] - data[1]) + Math.abs(data[at + 2] - data[2]) <= 12
      ) continue;
      const x = (at / 4) % width;
      const y = Math.floor(at / 4 / width);
      left = Math.min(left, x);
      top = Math.min(top, y);
      right = Math.max(right, x + 1);
      bottom = Math.max(bottom, y + 1);
    }
  }
  if (!right) return null;
  const { width, height } = pages[0];
  const x = Math.max(0, left - PAD);
  const y = Math.max(0, top - PAD);
  return { x, y, width: Math.min(width, right + PAD) - x, height: Math.min(height, bottom + PAD) - y };
}

async function measure(doc: PDFDocumentProxy) {
  const pages: ImageData[] = [];
  for (let number = 1; number <= doc.numPages; number += 1) {
    // One pixel to the point.
    const canvas = await drawPage(doc, number, 1);
    pages.push(canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height));
  }
  return contentBox(pages);
}

/**
 * The crop for `doc`: null shows the whole page, undefined is not measured yet.
 * The last song's crop stands until the next one is measured, so the sheet does not jump twice.
 */
export function useTrim(doc: PDFDocumentProxy | null, on: boolean) {
  const [box, setBox] = useState<Box | null | undefined>(undefined);
  useEffect(() => {
    // Switched off, the box is forgotten: it may be another song's by the next time.
    if (!on) return setBox(undefined);
    if (!doc) return;
    let alive = true;
    measure(doc).then(
      (next) => alive && setBox(next),
      () => alive && setBox(null),
    );
    return () => {
      alive = false;
    };
  }, [doc, on]);
  return on && doc ? box : null;
}
