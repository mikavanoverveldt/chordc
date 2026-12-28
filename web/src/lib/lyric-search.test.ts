import { describe, expect, it } from "vitest";
import type { LibraryChart } from "../api/types";
import { visibleCharts } from "./libraryOps";
import { lyricMatch } from "./lyricSearch";

function chart(title: string, words: string[], edited = 0): LibraryChart {
  return {
    path: `${title}.txt`, name: `${title}.txt`, title, artist: "", key: "", capo: null, pages: 1,
    warnings: 0, errors: 0, lyrics: false, edited, size: 0, folder: "", status: "clean", words,
  };
}

describe("searching the words", () => {
  const song = chart("Harbour", ["Chorus", "Don’t stop the lanterns, café lights"]);

  it("ignores punctuation and accents and marks the line's own spelling", () => {
    expect(lyricMatch(song, "dont stop")).toEqual(["", "Don’t stop", " the lanterns, café lights"]);
    expect(lyricMatch(song, "cafe lig")).toEqual([
      "…the lanterns, ", "café lig", "hts",
    ]);
  });

  it("starts at a word and needs three characters", () => {
    expect(lyricMatch(song, "lant")?.[1]).toBe("lant");
    expect(lyricMatch(song, "terns")).toBeNull();
    expect(lyricMatch(song, "la")).toBeNull();
    expect(lyricMatch(song, "...")).toBeNull();
  });

  it("lists charts found by name before charts found by their words", () => {
    const charts = [chart("Newer", ["lantern song"], 9), chart("Lantern", [], 1), chart("Other", [], 5)];
    const found = visibleCharts(charts, [], { kind: "all" }, "any", "lantern", {
      field: "edited", direction: "desc",
    });
    expect(found.map((item) => item.title)).toEqual(["Lantern", "Newer"]);
  });
});
