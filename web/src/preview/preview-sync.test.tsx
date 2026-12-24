import { describe, expect, it } from "vitest";
import type { SourceSpot } from "../api/types";
import { locate, spotAt } from "./previewSync";

const spot = (line: number, col: number, text: string, x0: number, x1: number, y0 = 10): SourceSpot => ({
  page: 0, line, col, length: text.length, text, x0, x1, y0, y1: y0 + 20,
});

describe("clicking the sheet", () => {
  const am = spot(2, 3, "Am7", 100, 140);
  const note = spot(2, 8, "hold", 120, 130, 0);
  const g = spot(2, 14, "G", 200, 215);

  it("takes the box under the pointer, the smallest when they overlap", () => {
    expect(spotAt([am, note, g], 105, 25, 3)).toBe(am);
    expect(spotAt([am, note, g], 125, 15, 3)).toBe(note);
  });

  it("forgives a near miss and leaves empty paper to the row", () => {
    expect(spotAt([am, g], 195, 20, 14)).toBe(g);
    expect(spotAt([am, g], 170, 20, 14)).toBeUndefined();
  });

  it("follows the words when lines were added above since the sheet was drawn", () => {
    const source = ": Verse\nC Am7 \"x\"";
    const hit = spot(2, 3, "Am7", 0, 1);
    expect(locate(source, hit)).toEqual({ line: 2, column: 3, length: 3 });
    expect(locate(`# new\n${source}`, hit)).toEqual({ line: 3, column: 3, length: 3 });
  });

  it("puts the caret on the line when the words are gone", () => {
    expect(locate("C\nF G", spot(2, 3, "Am7", 0, 1))).toEqual({ line: 2, column: 1, length: 0 });
  });
});
