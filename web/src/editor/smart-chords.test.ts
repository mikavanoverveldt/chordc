import { describe, expect, it } from "vitest";
import { chartChords, diatonicChords, keyAt, rankChords } from "./smartChords";

const names = (key: string, german = false) =>
  diatonicChords(key, german).slice(0, 7).map((chord) => chord.name).join(" ");

describe("smart chords", () => {
  it("spells the chords of a key", () => {
    expect(names("C")).toBe("C Dm Em F G Am Bdim");
    expect(names("F#")).toBe("F# G#m A#m B C# D#m E#dim");
    expect(names("Bbm")).toBe("Bbm Cdim Db Ebm Fm Gb Ab");
    expect(names("F", true)).toBe("F Gm Am B C Dm Edim");
    expect(names("H", true)).toBe("H C#m D#m E F# G#m A#dim");
    expect(diatonicChords("H minor hmm")).toEqual([]);
  });

  it("takes the key in force at the cursor", () => {
    const source = "---\nkey: C\n---\nC F\n[A]\nA D\n";
    expect(keyAt(source, "---\nkey: C\n---\nC ")).toBe("C");
    expect(keyAt(source, source)).toBe("A");
    expect(keyAt("C F\n", "C ")).toBe("");
  });

  it("reads the chart's chords from the tokens, most used first", () => {
    const tokens = [{ start: 0, end: 2, type: "chord" }, { start: 3, end: 7, type: "chord" },
      { start: 8, end: 10, type: "chord" }, { start: 11, end: 15, type: "chord" }];
    expect(chartChords("Am D/F# <G N.C.", [{ line: 1, tokens }])).toEqual(["Am", "D/F#", "G"]);
    expect(chartChords("Am D/F# G? G'", [{ line: 1, tokens: [
      { start: 0, end: 2, type: "chord" }, { start: 8, end: 10, type: "chord" },
      { start: 11, end: 13, type: "chord" },
    ] }])).toEqual(["G", "Am"]);
  });

  it("reads lower-case minor chords, comment lines and mode words", () => {
    const tokens = [{ start: 0, end: 1, type: "chord" }];
    expect(chartChords("a", [{ line: 1, tokens }])).toEqual(["a"]);
    expect(rankChords([], ["a"], "C")[0].detail).toBe("vi · in chart");
    expect(rankChords([], ["a"], "C").map((o) => o.label)).not.toContain("Am");
    expect(keyAt("# note\n---\nKey: D\n---\n", "")).toBe("D");
    expect(diatonicChords("A Minor")[0].name).toBe("Am");
  });

  it("ranks chart chords, then the key, then the rest", () => {
    const rest = ["Ab", "Am", "C", "G"].map((label) => ({ label, type: "constant", detail: "chord" }));
    const ranked = rankChords(rest, ["D/F#", "A-"], "C");
    const shown = ranked.map((o) => [o.label, o.detail, o.boost]);
    expect(shown.slice(0, 2)).toEqual([["D/F#", "in chart", 99], ["A-", "vi · in chart", 98]]);
    expect(shown).toContainEqual(["G", "V", 46]);
    // Written as `A-`: not suggested again as a chord of the key.
    expect(ranked.find((o) => o.label === "Am")).toEqual(rest[1]);
    expect(ranked.find((o) => o.label === "Ab")?.boost).toBeUndefined();
  });

  it("changes nothing without a key or chart chords", () => {
    const rest = [{ label: "C", type: "constant", detail: "chord" }];
    expect(rankChords(rest, [], "")).toEqual(rest);
  });
});
