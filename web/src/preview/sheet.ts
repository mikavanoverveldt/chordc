/**
 * What the preview is showing right now.
 *
 * A new compile is loaded and its visible pages are drawn off screen first;
 * only then is the whole sheet (document, page size, row boxes, bitmaps)
 * swapped in one commit, so the old pages stay up until the new ones exist.
 */
import { useEffect, useRef, useState, type RefObject } from "react";
import * as pdfjs from "pdfjs-dist";
import workerSrc from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import type { PDFDocumentProxy, RenderTask } from "pdfjs-dist";
import type { CompileResult, SourceRow, SourceSpot } from "../api/types";
import { isTouch } from "../lib/touch";
import { pageTop } from "./scroll";

pdfjs.GlobalWorkerOptions.workerSrc = workerSrc;

/** Pages this close to the viewport are kept drawn. */
export const DRAW_MARGIN = 400;

/** iOS shows a canvas past about 16 MP as blank, and has little canvas memory in total. */
const TOUCH_MAX_PIXELS = 8_000_000;

export type Sheet = {
  doc: PDFDocumentProxy;
  width: number;
  height: number;
  rows: SourceRow[];
  spots: SourceSpot[];
  bitmaps: Map<number, HTMLCanvasElement>;
};

/** Page box in CSS pixels, snapped to whole device pixels so it draws sharp. */
export function pageBox(width: number, height: number, cssWidth: number, dpr: number) {
  const boxWidth = Math.round(cssWidth * dpr) / dpr;
  const scale = boxWidth / width;
  return { width: boxWidth, height: Math.round(height * scale * dpr) / dpr, scale };
}

export async function drawPage(
  doc: PDFDocumentProxy,
  pageNumber: number,
  scale: number,
  onTask?: (task: RenderTask) => void,
  prepare?: (context: CanvasRenderingContext2D) => void,
): Promise<HTMLCanvasElement> {
  const page = await doc.getPage(pageNumber);
  let viewport = page.getViewport({ scale });
  const excess = isTouch() ? (viewport.width * viewport.height) / TOUCH_MAX_PIXELS : 0;
  if (excess > 1) viewport = page.getViewport({ scale: scale / Math.sqrt(excess) });
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(viewport.width));
  canvas.height = Math.max(1, Math.round(viewport.height));
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Canvas is not available");
  prepare?.(context);
  const task = page.render({ canvasContext: context, viewport });
  onTask?.(task);
  await task.promise;
  return canvas;
}

export function useDevicePixelRatio(): number {
  const [ratio, setRatio] = useState(() => window.devicePixelRatio || 1);
  useEffect(() => {
    const query = window.matchMedia?.(`(resolution: ${ratio}dppx)`);
    const update = () => setRatio(window.devicePixelRatio || 1);
    query?.addEventListener("change", update);
    return () => query?.removeEventListener("change", update);
  }, [ratio]);
  return ratio;
}

export function useSheet(
  pdf: ArrayBuffer | null,
  compile: CompileResult | null,
  scrollRef: RefObject<HTMLDivElement | null>,
  view: { cssWidth: (pageWidth: number) => number; dpr: number },
) {
  const [sheet, setSheet] = useState<Sheet | null>(null);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef({ compile, view });
  latest.current = { compile, view };

  useEffect(() => {
    if (!pdf) {
      // A new or closed tab clears the preview; a failed compile keeps the
      // previous bytes in the store, so the last good pages stay up.
      setSheet(null);
      setError(null);
      return;
    }
    let alive = true;
    let adopted = false;
    const task = pdfjs.getDocument({ data: new Uint8Array(pdf.slice(0)) });
    (async () => {
      try {
        const doc = await task.promise;
        const { compile: result, view: current } = latest.current;
        const size = result?.pageSize;
        const width = size?.width || 612;
        const height = size?.height || 792;
        const box = pageBox(width, height, current.cssWidth(width), current.dpr);
        const node = scrollRef.current;
        const bitmaps = new Map<number, HTMLCanvasElement>();
        for (let page = 1; node && page <= doc.numPages; page += 1) {
          const top = pageTop(page, box.height);
          if (top + box.height < node.scrollTop - DRAW_MARGIN) continue;
          if (top > node.scrollTop + node.clientHeight + DRAW_MARGIN) break;
          bitmaps.set(page, await drawPage(doc, page, box.scale * current.dpr));
          if (!alive) return;
        }
        if (!alive) return;
        adopted = true;
        setSheet({ doc, width, height, rows: result?.rows ?? [], spots: result?.spots ?? [], bitmaps });
        setError(null);
      } catch (cause) {
        if (alive) setError((cause as Error).message || "Could not render the PDF preview");
      }
    })();
    return () => {
      alive = false;
      if (!adopted) void task.destroy();
    };
  }, [pdf, scrollRef]);

  // Free the previous document once its replacement is on screen.
  const doc = sheet?.doc;
  useEffect(() => () => void doc?.destroy(), [doc]);

  return { sheet, error };
}
