/** Draw pages of a compiled PDF, keeping the old picture up until the new one is ready. */
import { useEffect, useRef, useState } from "react";
import * as pdfjs from "pdfjs-dist";
import type { PDFDocumentProxy, RenderTask } from "pdfjs-dist";
import { drawPage, pageBox, useDevicePixelRatio } from "../preview/sheet";
import type { Box } from "./trimMargins";

export function usePdf(pdf: ArrayBuffer | null) {
  const [loaded, setLoaded] = useState<{ doc: PDFDocumentProxy; from: ArrayBuffer } | null>(null);
  const doc = loaded?.doc ?? null;
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setError(null);
    if (!pdf) {
      setLoaded(null);
      return;
    }
    let alive = true;
    let adopted = false;
    const task = pdfjs.getDocument({ data: new Uint8Array(pdf.slice(0)) });
    task.promise.then(
      (next) => {
        if (!alive) return;
        adopted = true;
        setLoaded({ doc: next, from: pdf });
      },
      (cause: Error) => alive && setError(cause.message || "Could not draw the sheet"),
    );
    return () => {
      alive = false;
      if (!adopted) void task.destroy();
    };
  }, [pdf]);

  // Free a document once it is replaced or the viewer closes.
  useEffect(() => () => void doc?.destroy(), [doc]);

  /** `from` is the PDF `doc` was opened from, which lags `pdf` while loading. */
  return { doc, from: loaded?.from ?? null, error };
}

export function SheetPage({
  doc,
  pageNumber,
  width,
  height,
  crop,
}: {
  doc: PDFDocumentProxy;
  pageNumber: number;
  width: number;
  height: number;
  /** Show only this part of the page, filling width × height. */
  crop?: Box | null;
}) {
  const host = useRef<HTMLDivElement>(null);
  const dpr = useDevicePixelRatio();

  useEffect(() => {
    let alive = true;
    let task: RenderTask | undefined;
    (async () => {
      const natural = (await doc.getPage(pageNumber)).getViewport({ scale: 1 });
      const full = crop ? (width * natural.width) / crop.width : width;
      const box = pageBox(natural.width, natural.height, full, dpr);
      if (!alive) return;
      const canvas = await drawPage(doc, pageNumber, box.scale * dpr, (next) => (task = next));
      if (!alive) return;
      // Stretched to the box, so a resize scales the old bitmap meanwhile.
      const percent = (part: number, of: number) => `${(100 * part) / of}%`;
      canvas.style.cssText = crop
        ? `position:absolute;max-width:none;left:${percent(-crop.x, crop.width)};top:${percent(-crop.y, crop.height)};` +
          `width:${percent(natural.width, crop.width)};height:${percent(natural.height, crop.height)}`
        : "display:block;width:100%;height:100%";
      host.current?.replaceChildren(canvas);
    })().catch(() => {
      /* cancelled, or replaced mid-draw: the old bitmap stays */
    });
    return () => {
      alive = false;
      task?.cancel();
    };
  }, [doc, pageNumber, width, dpr, crop]);

  return (
    <div
      ref={host}
      className="sheet-page"
      role="img"
      aria-label={`Page ${pageNumber}`}
      style={{ width, height, position: "relative", overflow: "hidden" }}
    />
  );
}
