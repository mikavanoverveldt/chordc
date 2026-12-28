/**
 * Dark stage mode: light ink on black. Only the canvases of the sheet on screen
 * are painted differently; the PDF, and so print and export, stays white.
 */
import { useViewOption } from "./viewOptions";

export const STAGE_DARK = "stage-dark";

/**
 * Greys swap ends; a colour keeps its hue and is lifted until it reads on black.
 * A sheet already on dark paper keeps its light greys.
 */
export function stageColor(color: string, darkPaper = false): string {
  if (!/^#[0-9a-f]{6}$/i.test(color)) return color;
  const rgb = [1, 3, 5].map((at) => parseInt(color.slice(at, at + 2), 16) / 255);
  const max = Math.max(...rgb);
  const min = Math.min(...rgb);
  const chroma = max - min;
  const light = (max + min) / 2;
  let out = darkPaper && light >= 0.5 ? rgb : rgb.map((value) => 1 - value);
  if (chroma >= 0.1) {
    const lifted = Math.max(light, 1 - light, 0.65);
    const next = (chroma / (1 - Math.abs(2 * light - 1))) * (1 - Math.abs(2 * lifted - 1));
    out = rgb.map((value) => lifted - next / 2 + ((value - min) / chroma) * next);
  }
  return "#" + out.map((value) => Math.round(value * 255).toString(16).padStart(2, "0")).join("");
}

/**
 * Makes everything painted on the context use stage colours. The first path a
 * compiled sheet fills is its paper (any colour, from Sheet options), which turns
 * black. The style is put back after each call, so a colour that pdf.js reads and
 * sets again is never converted twice.
 */
export function darkenInk(context: CanvasRenderingContext2D) {
  let paper: string | undefined;
  let darkPaper = false;
  const wrap = (method: "fill" | "stroke" | "fillRect" | "strokeRect" | "fillText" | "strokeText") => {
    const style = method.startsWith("fill") ? "fillStyle" : "strokeStyle";
    const paint = (context[method] as (...args: unknown[]) => void).bind(context);
    context[method] = (...args: unknown[]) => {
      const own = context[style];
      if (typeof own === "string") {
        if (method === "fill" && paper === undefined) {
          paper = own;
          const sum = [1, 3, 5].reduce((all, at) => all + parseInt(own.slice(at, at + 2), 16), 0);
          darkPaper = sum < 384;
        }
        context[style] = own === paper ? "#000000" : stageColor(own, darkPaper);
      }
      paint(...args);
      context[style] = own;
    };
  };
  (["fill", "stroke", "fillRect", "strokeRect", "fillText", "strokeText"] as const).forEach(wrap);
}

/** Tells the stylesheet, so the desk and the bars go dark even before a page is drawn. */
export function StageDark() {
  const [on] = useViewOption(STAGE_DARK, false);
  return on ? <span className="stage-dark" hidden /> : null;
}
