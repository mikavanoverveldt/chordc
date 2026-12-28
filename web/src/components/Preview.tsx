import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useEditor } from "../app/store";
import type { SourceRow, SourceSpot } from "../api/types";
import {
  DRAW_MARGIN,
  drawPage,
  pageBox,
  useDevicePixelRatio,
  useSheet,
  type Sheet,
} from "../preview/sheet";
import { attachPinch, type Point } from "../preview/pinch";
import { locate, spotAt } from "../preview/previewSync";
import { isTouch, useTouch } from "../lib/touch";
import { timeAgo } from "../lib/utils";
import { frontMatterLineCount } from "../lib/frontmatter";
import { ChevronLeftIcon, ChevronRightIcon, FitWidthIcon, MinusIcon, PlusIcon } from "./icons";
import {
  clampPage,
  pageAtScroll,
  scrollAnchor,
  scrollTopForAnchor,
  scrollTopForPage,
} from "../preview/scroll";

type Zoom = "fit" | number;

/** Touch: a phone unmounts the preview on every switch to the source, so keep its place per tab. */
const remembered = new Map<string, { zoom: Zoom; at: ReturnType<typeof scrollAnchor>; left: number }>();

type PreviewPageProps = {
  sheet: Sheet;
  pageNumber: number;
  pageWidth: number;
  pageHeight: number;
  scale: number;
  dpr: number;
  rows: SourceRow[];
  activeLine: number;
  scrollRoot: HTMLDivElement | null;
  onJump: (line: number, spot?: SourceSpot) => void;
};

/**
 * One page in the continuous preview.
 *
 * The box is sized from the document geometry, so the scroll height is right
 * before pdf.js draws anything. The old bitmap stays (stretched if the zoom
 * changed) until the new one is ready; leaving the viewport releases it.
 */
function PreviewPage({
  sheet,
  pageNumber,
  pageWidth,
  pageHeight,
  scale,
  dpr,
  rows,
  activeLine,
  scrollRoot,
  onJump,
}: PreviewPageProps) {
  // Hidden metadata cannot be selected, so its header text is not a target.
  const { activeTab, preferences } = useEditor();
  const hidden = preferences.hideFrontMatter ? frontMatterLineCount(activeTab?.source ?? "") : 0;

  const onClick = (event: React.MouseEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    // `detail` is 0 for the keyboard, which activates a whole row.
    const spot = event.detail
      ? spotAt(
          sheet.spots.filter((item) => item.page === pageNumber - 1 && item.line > hidden),
          (event.clientX - box.left) / scale,
          (event.clientY - box.top) / scale,
          (isTouch() ? 14 : 3) / scale,
        )
      : undefined;
    const row = (event.target as HTMLElement).dataset.rowLine;
    if (spot) onJump(spot.line, spot);
    else if (row) onJump(Number(row));
  };

  const holderRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const drawnRef = useRef<{ doc: Sheet["doc"]; width: number } | null>(null);
  const [visible, setVisible] = useState(() => sheet.bitmaps.has(pageNumber));
  const [error, setError] = useState<string | null>(null);

  const paint = useCallback((doc: Sheet["doc"], bitmap: HTMLCanvasElement) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    canvas.width = bitmap.width;
    canvas.height = bitmap.height;
    canvas.getContext("2d")?.drawImage(bitmap, 0, 0);
    drawnRef.current = { doc, width: bitmap.width };
  }, []);

  useEffect(() => {
    const node = holderRef.current;
    if (!node || !scrollRoot) return;
    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[entries.length - 1];
        if (entry) setVisible(entry.isIntersecting);
      },
      { root: scrollRoot, rootMargin: `${DRAW_MARGIN}px 0px` },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [scrollRoot]);

  // A new sheet arrives with its visible pages drawn: show them in the same
  // frame as the new geometry and row boxes.
  useLayoutEffect(() => {
    const bitmap = sheet.bitmaps.get(pageNumber);
    if (bitmap) paint(sheet.doc, bitmap);
  }, [sheet, pageNumber, paint]);

  useEffect(() => {
    if (!visible) {
      const canvas = canvasRef.current;
      if (canvas && drawnRef.current) {
        canvas.width = 0;
        canvas.height = 0;
        drawnRef.current = null;
      }
      return;
    }
    const drawn = drawnRef.current;
    const wanted = Math.round(pageWidth * dpr);
    if (drawn && drawn.doc === sheet.doc && Math.abs(drawn.width - wanted) <= 1) return;
    let cancelled = false;
    let task: { cancel: () => void } | null = null;
    // While zooming or dragging the splitter, wait for the size to settle.
    const timer = window.setTimeout(
      () => {
        drawPage(sheet.doc, pageNumber, scale * dpr, (next) => (task = next))
          .then((bitmap) => {
            if (cancelled) return;
            paint(sheet.doc, bitmap);
            setError(null);
          })
          .catch((cause: Error) => {
            if (!cancelled && cause.name !== "RenderingCancelledException") {
              setError(cause.message || "Could not render this page");
            }
          });
      },
      drawn?.doc === sheet.doc ? 90 : 0,
    );
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      task?.cancel();
    };
  }, [visible, sheet, pageNumber, pageWidth, scale, dpr, paint]);

  return (
    <div
      ref={holderRef}
      className="preview-page"
      style={{ width: pageWidth, height: pageHeight }}
      data-page={pageNumber}
      aria-label={`PDF page ${pageNumber}`}
    >
      <canvas ref={canvasRef} className="preview-canvas" aria-hidden="true" />
      <div className="preview-overlay" onClick={onClick}>
        {rows.filter((row) => row.line > hidden).map((row) => (
          <button
            key={`${row.line}-${row.top}`}
            type="button"
            className={`preview-row ${
              row.line === activeLine || row.lines?.includes(activeLine) ? "is-active" : ""
            }`}
            style={{ top: row.top * scale, height: Math.max(8, (row.bottom - row.top) * scale) }}
            data-row-line={row.line}
            aria-label={`Jump to source line ${row.line}`}
            title={`Source line ${row.line}`}
          />
        ))}
      </div>
      {error && (
        <div className="preview-page-error" role="alert">
          {error}
        </div>
      )}
    </div>
  );
}

/** A blank sheet while the first page is drawn. */
function SheetSkeleton({ width, height }: { width: number; height: number }) {
  return (
    <div className="preview-pages">
      <div className="preview-page preview-skeleton" style={{ width, height }} aria-hidden="true">
        <span /><span /><span /><span /><span />
      </div>
    </div>
  );
}

export function Preview() {
  const editor = useEditor();
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const anchorRef = useRef<ReturnType<typeof scrollAnchor> | null>(null);
  const geometryRef = useRef({ pageHeight: 0, pageCount: 0 });
  const [page, setPage] = useState(1);
  const restoreRef = useRef(isTouch() ? remembered.get(editor.activeId ?? "") : undefined);
  const [zoom, setZoom] = useState<Zoom>(() => restoreRef.current?.zoom ?? "fit");
  const [width, setWidth] = useState(640);
  const dpr = useDevicePixelRatio();

  const cssWidth = useCallback(
    (baseWidth: number) => (zoom === "fit" ? Math.max(240, width) : baseWidth * zoom),
    [zoom, width],
  );
  const { sheet, error: renderError } = useSheet(editor.pdf, editor.compile, scrollRef, {
    cssWidth,
    dpr,
  });
  const baseWidth = sheet?.width ?? (editor.compile?.pageSize.width || 612);
  const baseHeight = sheet?.height ?? (editor.compile?.pageSize.height || 792);
  const {
    width: pageWidth,
    height: pageHeight,
    scale,
  } = pageBox(baseWidth, baseHeight, cssWidth(baseWidth), dpr);
  const pageCount = sheet?.doc.numPages ?? 0;
  const currentPage = clampPage(page, pageCount);

  const rowsByPage = useMemo(() => {
    const map = new Map<number, SourceRow[]>();
    for (const row of sheet?.rows ?? []) {
      const list = map.get(row.page);
      if (list) list.push(row);
      else map.set(row.page, [row]);
    }
    return map;
  }, [sheet]);

  // -- measure available width ---------------------------------------
  useEffect(() => {
    const node = scrollRef.current;
    if (!node) return;
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0];
      // A hidden pane measures zero; keep the last real width.
      if (entry && entry.contentRect.width > 0) setWidth(entry.contentRect.width);
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  // -- keep the same page and position when zoom or width changes -----
  useLayoutEffect(() => {
    const node = scrollRef.current;
    const previous = geometryRef.current;
    if (
      node &&
      previous.pageHeight > 0 &&
      pageHeight > 0 &&
      Math.abs(previous.pageHeight - pageHeight) > 0.5
    ) {
      const anchor =
        anchorRef.current ??
        scrollAnchor(
          node.scrollTop,
          node.clientHeight,
          previous.pageHeight,
          previous.pageCount,
        );
      node.scrollTop = scrollTopForAnchor(anchor, pageHeight, pageCount);
      // Zoomed past the pane: stay centred on the page.
      node.scrollLeft = (node.scrollWidth - node.clientWidth) / 2;
      anchorRef.current = null;
    }
    geometryRef.current = { pageHeight, pageCount };
    if (node && pageHeight > 0) {
      const visible = pageAtScroll(
        node.scrollTop,
        node.clientHeight,
        pageHeight,
        pageCount,
      );
      setPage((value) => (value === visible ? value : visible));
    }
  }, [pageHeight, pageCount]);

  const updatePageFromScroll = useCallback(() => {
    const node = scrollRef.current;
    if (!node || pageHeight <= 0) return;
    const visible = pageAtScroll(
      node.scrollTop,
      node.clientHeight,
      pageHeight,
      pageCount,
    );
    setPage((value) => (value === visible ? value : visible));
  }, [pageHeight, pageCount]);

  const changeZoom = useCallback(
    (next: Zoom) => {
      const node = scrollRef.current;
      if (node && pageHeight > 0) {
        anchorRef.current = scrollAnchor(
          node.scrollTop,
          node.clientHeight,
          pageHeight,
          pageCount,
        );
      }
      setZoom(next);
    },
    [pageHeight, pageCount],
  );

  const stepZoom = useCallback(
    (delta: number) => {
      const current = zoom === "fit" ? scale : zoom;
      changeZoom(Math.min(3, Math.max(0.25, Number((current + delta).toFixed(2)))));
    },
    [changeZoom, scale, zoom],
  );

  const goToPage = useCallback(
    (value: number) => {
      const next = clampPage(value, pageCount);
      setPage(next);
      const node = scrollRef.current;
      if (node && pageHeight > 0) {
        node.scrollTo({
          top: scrollTopForPage(next, pageHeight, pageCount),
          behavior: "auto",
        });
      }
    },
    [pageCount, pageHeight],
  );

  // -- editor cursor → preview row, only for explicit jumps ----------
  const jump = editor.previewJump;
  useEffect(() => {
    const container = scrollRef.current;
    if (!container || !jump) return;
    const target = container.querySelector<HTMLElement>(
      `[data-row-line="${jump.line}"]`,
    );
    target?.scrollIntoView({ block: "nearest", behavior: "auto" });
  }, [jump]);

  // -- touch: remember the place, and restore it after a remount ------
  const remember = useCallback(() => {
    const node = scrollRef.current;
    const id = editor.activeId;
    if (!isTouch() || !node || !id || !sheet || restoreRef.current || pageHeight <= 0) return;
    remembered.set(id, {
      zoom,
      at: scrollAnchor(node.scrollTop, node.clientHeight, pageHeight, pageCount),
      left: node.scrollLeft,
    });
  }, [editor.activeId, sheet, zoom, pageHeight, pageCount]);

  useLayoutEffect(() => {
    const node = scrollRef.current;
    const saved = restoreRef.current;
    if (!node || !saved || !sheet || pageHeight <= 0) return;
    node.scrollTop = scrollTopForAnchor(saved.at, pageHeight, pageCount);
    node.scrollLeft = saved.left;
    restoreRef.current = undefined;
    updatePageFromScroll();
  }, [sheet, pageHeight, pageCount, updatePageFromScroll]);

  useEffect(() => remember(), [remember]);

  // -- touch: pinch zooms the sheet, not the whole app ----------------
  const touch = useTouch();
  const fitScale = pageBox(baseWidth, baseHeight, Math.max(240, width), dpr).scale;
  const zoomRef = useRef({ scale, fitScale });
  zoomRef.current = { scale, fitScale };
  /** The spot on a page that has to end up under the fingers once redrawn. */
  const pinchedRef = useRef<{ page: HTMLElement; fx: number; fy: number; centre: Point } | null>(null);

  const settlePinch = useCallback(() => {
    const node = scrollRef.current;
    const pinched = pinchedRef.current;
    if (!node || !pinched) return;
    pinchedRef.current = null;
    pinched.page.parentElement!.style.transform = "";
    const box = node.getBoundingClientRect();
    const page = pinched.page.getBoundingClientRect();
    node.scrollLeft += page.left + pinched.fx * page.width - box.left - pinched.centre.x;
    node.scrollTop += page.top + pinched.fy * page.height - box.top - pinched.centre.y;
  }, []);

  useLayoutEffect(() => settlePinch(), [pageWidth, settlePinch]);

  useEffect(() => {
    const node = scrollRef.current;
    if (!touch || !node) return;
    let from: { page: HTMLElement; fx: number; fy: number; centre: Point } | null = null;
    const clamp = (factor: number) => {
      const { scale: now, fitScale: fit } = zoomRef.current;
      return Math.min(Math.max(3, fit) / now, Math.max(fit / now, factor));
    };
    return attachPinch(node, {
      start: (centre) => {
        from = null;
        const pages = node.querySelector<HTMLElement>(".preview-pages");
        if (!pages) return;
        const box = node.getBoundingClientRect();
        const x = box.left + centre.x;
        const y = box.top + centre.y;
        const distance = (page: Element) => {
          const rect = page.getBoundingClientRect();
          return Math.max(rect.top - y, y - rect.bottom, 0);
        };
        const [page] = [...pages.querySelectorAll<HTMLElement>(".preview-page")].sort(
          (a, b) => distance(a) - distance(b),
        );
        if (!page) return;
        const rect = page.getBoundingClientRect();
        const all = pages.getBoundingClientRect();
        pages.style.transformOrigin = `${x - all.left}px ${y - all.top}px`;
        from = { page, fx: (x - rect.left) / rect.width, fy: (y - rect.top) / rect.height, centre };
      },
      move: (factor, centre) => {
        if (!from) return;
        const dx = centre.x - from.centre.x;
        const dy = centre.y - from.centre.y;
        from.page.parentElement!.style.transform = `translate(${dx}px, ${dy}px) scale(${clamp(factor)})`;
      },
      commit: (factor, centre) => {
        if (!from) return;
        const { scale: now, fitScale: fit } = zoomRef.current;
        const next = now * clamp(factor);
        const fitted = next <= fit * 1.02;
        pinchedRef.current = { ...from, centre };
        from = null;
        setZoom(fitted ? "fit" : next);
        // Nothing to redraw at a limit: drop the live transform now.
        if (Math.abs((fitted ? fit : next) - now) < 0.002) settlePinch();
      },
    });
  }, [touch, settlePinch]);

  const onScroll = () => {
    updatePageFromScroll();
    remember();
  };

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "ArrowRight" || event.key === "PageDown") {
      event.preventDefault();
      goToPage(currentPage + 1);
    } else if (event.key === "ArrowLeft" || event.key === "PageUp") {
      event.preventDefault();
      goToPage(currentPage - 1);
    } else if (event.key === "+" || event.key === "=") {
      event.preventDefault();
      stepZoom(0.15);
    } else if (event.key === "-") {
      event.preventDefault();
      stepZoom(-0.15);
    } else if (event.key === "0") {
      event.preventDefault();
      changeZoom("fit");
    }
  };

  const jumpToSource = useCallback(
    (line: number, spot?: SourceSpot) => {
      const jump = () => {
        if (!spot) return editor.jumpToLine(line, 1);
        const at = locate(editor.editorRef.current?.getValue() ?? "", spot);
        editor.jumpToLine(at.line, at.column, at.length);
      };
      // One pane: the editor has to be mounted before it can be moved.
      if (editor.singlePane === "preview") {
        editor.setSinglePane("editor");
        window.setTimeout(jump, 50);
      } else jump();
    },
    [editor],
  );

  // While a retry is compiling, keep the last failure up so it does not blink.
  const failureRef = useRef<{ failed: boolean; since: number | null; message: string | null } | null>(
    null,
  );
  if (editor.compileStatus !== "compiling") {
    failureRef.current =
      editor.compileStatus === "stale" || editor.compileStatus === "error"
        ? {
            failed: editor.compileStatus === "error",
            since: editor.staleSince,
            message: editor.compileError,
          }
        : null;
  }
  const failure = failureRef.current;
  const loading = editor.compileStatus === "compiling" || Boolean(editor.pdf && !sheet);

  return (
    <section className="preview" aria-label="PDF preview" data-feature="T-11">
      <div className="preview-toolbar" role="toolbar" aria-label="Preview controls">
        <div className="toolbar-group">
          <button
            type="button"
            className="icon-button"
            aria-label="Previous page"
            title="Previous page (Page Up)"
            onClick={() => goToPage(currentPage - 1)}
            disabled={currentPage <= 1}
          >
            <ChevronLeftIcon />
          </button>
          <span className="page-count" aria-live="polite">
            <input
              className="page-input"
              type="number"
              min={1}
              max={Math.max(1, pageCount)}
              value={currentPage}
              aria-label="Page number"
              disabled={pageCount <= 1}
              onChange={(event) => goToPage(Number(event.target.value) || 1)}
            />
            <span aria-hidden="true">/</span> {pageCount || "–"}
          </span>
          <button
            type="button"
            className="icon-button"
            aria-label="Next page"
            title="Next page (Page Down)"
            onClick={() => goToPage(currentPage + 1)}
            disabled={currentPage >= pageCount}
          >
            <ChevronRightIcon />
          </button>
        </div>
        <div className="toolbar-group">
          <button
            type="button"
            className="icon-button"
            aria-label="Zoom out"
            title="Zoom out (-)"
            onClick={() => stepZoom(-0.15)}
          >
            <MinusIcon />
          </button>
          <button
            type="button"
            className="zoom-label"
            onClick={() => changeZoom("fit")}
            title="Reset to fit width"
          >
            {Math.round(scale * 100)}%
          </button>
          <button
            type="button"
            className="icon-button"
            aria-label="Zoom in"
            title="Zoom in (+)"
            onClick={() => stepZoom(0.15)}
          >
            <PlusIcon />
          </button>
          <span className="toolbar-sep" aria-hidden="true" />
          <button
            type="button"
            className="icon-button"
            aria-label="Fit width"
            aria-pressed={zoom === "fit"}
            title="Fit width (0)"
            onClick={() => changeZoom("fit")}
          >
            <FitWidthIcon />
          </button>
        </div>
      </div>

      <div className="preview-desk">
        <div
          ref={scrollRef}
          className="preview-scroll"
          tabIndex={0}
          onScroll={onScroll}
          onKeyDown={onKeyDown}
          role="region"
          aria-label={`PDF page ${currentPage} of ${pageCount || 1}`}
        >
          {renderError ? (
            <div className="preview-error" role="alert">
              <strong>PDF preview unavailable</strong>
              <p>{renderError}</p>
              {editor.compile?.html && (
                <div className="preview-html-fallback" dangerouslySetInnerHTML={{ __html: editor.compile.html }} />
              )}
            </div>
          ) : sheet ? (
            <div className="preview-pages">
              {Array.from({ length: pageCount }, (_, index) => (
                <PreviewPage
                  key={index}
                  sheet={sheet}
                  pageNumber={index + 1}
                  pageWidth={pageWidth}
                  pageHeight={pageHeight}
                  scale={scale}
                  dpr={dpr}
                  rows={rowsByPage.get(index) ?? []}
                  activeLine={editor.activeLine}
                  scrollRoot={scrollRef.current}
                  onJump={jumpToSource}
                />
              ))}
            </div>
          ) : loading ? (
            <>
              <span className="sr-only" role="status">Compiling…</span>
              <SheetSkeleton width={pageWidth} height={pageHeight} />
            </>
          ) : (
            <div className="preview-empty">
              <h2>No preview yet</h2>
              <p>
                {failure
                  ? "Fix the problem below and the sheet will appear here."
                  : "The sheet appears here once the chart compiles."}
              </p>
            </div>
          )}
        </div>

        {failure && (
          <div
            className={`preview-banner ${failure.failed ? "banner-error" : "banner-warn"}`}
            role="status"
            data-testid="stale-marker"
          >
            <strong>{failure.failed ? "Compile failed" : "Preview is stale"}</strong>
            <span>
              {failure.since && sheet ? `Last good preview from ${timeAgo(failure.since)}. ` : ""}
              {failure.message}
            </span>
          </div>
        )}
      </div>
    </section>
  );
}
