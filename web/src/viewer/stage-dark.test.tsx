import { act, render, waitFor } from "@testing-library/react";
import { drawPage } from "../preview/sheet";
import { printSheet } from "./printSheet";
import { SheetPage } from "./SheetPage";
import { darkenInk, stageColor, STAGE_DARK } from "./stageDark";
import { setViewOption } from "./viewOptions";

vi.mock("pdfjs-dist", () => ({}));
vi.mock("../preview/sheet", () => ({
  drawPage: vi.fn(async () => document.createElement("canvas")),
  pageBox: () => ({ width: 100, height: 100, scale: 1 }),
  useDevicePixelRatio: () => 1,
}));
const doc = { numPages: 1, getPage: async () => ({ getViewport: () => ({ width: 100, height: 100 }) }) } as never;

it("swaps black and white and keeps a colour's hue, light enough for black", () => {
  expect(stageColor("#ffffff")).toBe("#000000");
  expect(stageColor("#000000")).toBe("#ffffff");
  for (const [ink, strongest] of [["#bf0d0d", 0], ["#4f8d08", 1], ["#2b4d8d", 2]] as const) {
    const rgb = [1, 3, 5].map((at) => parseInt(stageColor(ink).slice(at, at + 2), 16));
    expect(rgb.indexOf(Math.max(...rgb))).toBe(strongest);
    expect((Math.max(...rgb) + Math.min(...rgb)) / 510).toBeGreaterThan(0.6);
  }
  expect(stageColor("rgba(0, 0, 0, 0.5)")).toBe("rgba(0, 0, 0, 0.5)");
});

it("paints in stage colours and leaves the context's own style alone", () => {
  const painted: string[] = [];
  const context = { fillStyle: "#ffffff", strokeStyle: "#000000" } as unknown as CanvasRenderingContext2D;
  for (const method of ["fill", "stroke", "fillRect", "strokeRect", "fillText", "strokeText"] as const) {
    context[method] = () => void painted.push(String(method.startsWith("fill") ? context.fillStyle : context.strokeStyle));
  }
  darkenInk(context);
  context.fillRect(0, 0, 1, 1);
  context.stroke();
  context.fillRect(0, 0, 1, 1);
  expect(painted).toEqual(["#000000", "#ffffff", "#000000"]);
  expect([context.fillStyle, context.strokeStyle]).toEqual(["#ffffff", "#000000"]);
});

it("turns any paper black and leaves ink readable on it", () => {
  const sheet = (paper: string, ink: string) => {
    const painted: string[] = [];
    const context = { fillStyle: "" } as unknown as CanvasRenderingContext2D;
    for (const method of ["fill", "stroke", "fillRect", "strokeRect", "fillText", "strokeText"] as const) {
      context[method] = () => void painted.push(String(context.fillStyle));
    }
    darkenInk(context);
    for (const color of [paper, ink]) {
      context.fillStyle = color;
      context.fill();
    }
    return painted;
  };
  expect(sheet("#fff8e0", "#000000")).toEqual(["#000000", "#ffffff"]);
  expect(sheet("#101020", "#eeeeee")).toEqual(["#000000", "#eeeeee"]);
});

it("darkens the sheet on screen only when on, and never the printed one", async () => {
  window.localStorage.clear();
  window.print = vi.fn();
  const inks = () => vi.mocked(drawPage).mock.calls.map((call) => call[4]);
  render(<SheetPage doc={doc} pageNumber={1} width={100} height={100} />);
  await waitFor(() => expect(inks()).toEqual([undefined]));
  act(() => setViewOption(STAGE_DARK, true));
  await waitFor(() => expect(inks()).toEqual([undefined, darkenInk]));
  await printSheet(doc);
  expect(inks()[2]).toBeUndefined();
});
