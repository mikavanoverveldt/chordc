import { describe, expect, it } from "vitest";
import { PROGRESSIONS, keyAt, parseKey, placeBlock, writeProgression } from "./progressions";

const write = (id: string, key: string, german = false) =>
  writeProgression(PROGRESSIONS.find((item) => item.id === id)!, parseKey(key, german)!, german).text;

describe("progressions", () => {
  it("spells chords for the key", () => {
    expect(write("axis", "Eb")).toBe("Eb Bb Cm Ab");
    expect(write("axis", "E")).toBe("E B C#m A");
    expect(write("two-five-one", "F")).toBe("Gm7 C7 Fmaj7 Fmaj7");
    expect(write("blues-8", "A")).toBe("A7 E7 D7 D7\nA7 E7 A7 E7");
  });

  it("uses the minor form or the relative key", () => {
    expect(write("andalusian", "Am")).toBe("Am G F E");
    expect(write("andalusian", "C")).toBe("Am G F E");
    expect(write("axis", "F# minor")).toBe("A E F#m D");
    expect(write("two-five-one", "Am")).toBe("Bm7b5 E7 Am Am");
  });

  it("does not take mixolydian for minor", () => {
    expect(write("axis", "G mixolydian")).toBe("G D Em C");
    expect(write("axis", "D dorian")).toBe("F C Dm Bb");
  });

  it("reads and writes German note names", () => {
    expect(write("axis", "B", true)).toBe("B F Gm Eb");
    expect(write("axis", "G", true)).toBe("G D Em C");
    expect(write("axis", "E", true)).toBe("E H C#m A");
  });

  it("takes the key change in effect at the cursor", () => {
    const source = "---\nkey: C\n---\n: Verse\nC G\n[D]\nD A\n";
    expect(keyAt(source, 5)).toBe("C");
    expect(keyAt(source, 7)).toBe("D");
    expect(keyAt(source, 2)).toBe("D");
  });

  it("gives the chords lines of their own and stays out of the front matter", () => {
    const apply = (source: string, line: number) => {
      const { start, end, text } = placeBlock(source, line, "C G");
      return source.slice(0, start) + text + source.slice(end);
    };
    expect(apply(": Verse\nAm F", 1)).toBe(": Verse\nC G\nAm F");
    expect(apply("Am F\n- some words\n; more\nC", 1)).toBe("Am F\n- some words\n; more\nC G\nC");
    expect(apply("Am\nb- words", 1)).toBe("Am\nb- words\nC G");
    expect(apply(": Verse\n\nAm", 2)).toBe(": Verse\nC G\nAm");
    expect(apply(": Verse\n", 2)).toBe(": Verse\nC G\n");
    expect(apply("---\nkey: C\n---\n: Verse\n", 2)).toBe("---\nkey: C\n---\n: Verse\nC G\n");
  });
});
