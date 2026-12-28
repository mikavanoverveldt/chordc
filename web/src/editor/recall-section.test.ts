import { describe, expect, it } from "vitest";
import { sectionFolds } from "./folds";

describe("@ recall lines", () => {
  it("stay visible when the section above is folded", () => {
    const source = ": Verse\nC G\n@Chorus\nF C\n";
    const [verse] = sectionFolds(source);
    expect(source.slice(verse.from, verse.to)).toBe("\nC G\n");
  });
});
