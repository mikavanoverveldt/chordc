import { describe, expect, it } from "vitest";
import { applyEdits, chordNames, noteNames, parseShape, shapeToken, type Quality } from "./defineDiagram";

const GUITAR = [40, 45, 50, 55, 59, 64];
const UKULELE = [67, 60, 64, 69];
const QUALITIES: Quality[] = [
  ["", [0, 4, 7], []],
  ["m", [0, 3, 7], []],
  ["m7", [0, 3, 7, 10], [7]],
  ["6", [0, 4, 7, 9], [7]],
];
const names = (frets: string, target = "", tuning = GUITAR) =>
  chordNames(parseShape(frets), tuning, QUALITIES, target);

describe("names for clicked notes", () => {
  it("puts the root-position name first", () => {
    expect(names("x32010")[0]).toBe("C");
    expect(names("x02010")[0]).toBe("Am7");
    // The chart's own name leads when the notes make it.
    expect(names("x02010", "C6/A")[0]).toBe("C6/A");
  });

  it("names a bass note under the chord, spelled like the chart", () => {
    expect(names("200232")[0]).toBe("D/F#");
    expect(names("x13331", "Bb")[0]).toBe("Bb");
    expect(names("x10232", "D/Bb")[0]).toBe("D/Bb");
  });

  it("ignores the bass of a re-entrant ukulele", () => {
    expect(names("0003", "C", UKULELE)[0]).toBe("C");
    expect(names("0003", "C/E", UKULELE)[0]).toBe("C");
  });

  it("spells the notes for the chord", () => {
    const spelled = (like: string, ...pcs: number[]) => pcs.map((pc) => noteNames(like)[pc]);
    expect(spelled("Ebm", 3, 6, 10)).toEqual(["Eb", "Gb", "Bb"]);
    expect(spelled("Gm7", 10, 5)).toEqual(["Bb", "F"]);
    expect(spelled("E", 4, 8, 11)).toEqual(["E", "G#", "B"]);
  });

  it("has no name for nothing", () => {
    expect(names("xxxxxx")).toEqual([]);
  });
});

describe("the written line", () => {
  it("keeps high frets from reading as a chord name", () => {
    expect(shapeToken(parseShape("x32010"), "")).toBe("x32010");
    expect(shapeToken(parseShape("accbaa"), "")).toBe("accbaa000000");
    expect(shapeToken(parseShape("x32010"), "032010")).toBe("x32010032010");
  });

  it("inserts the definition and dots the chord in one pass", () => {
    const next = applyEdits("C G\n", [
      { edit: { line: 1, before: "/// C ", after: "\n", insert: true }, text: "x32010" },
      { edit: { line: 1, before: "C", after: " G", insert: false }, text: "." },
    ]);
    expect(next).toBe("/// C x32010\n\nC. G\n");
  });
});
