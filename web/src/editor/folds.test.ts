import { expect, it } from "vitest";
import { isSectionLine } from "./folds";

it("knows section lines, also from pasted songs", () => {
  for (const line of [": Verse", "[Chorus]", "[verse 2]", "Bridge:", "Pre Chorus:"]) {
    expect(isSectionLine(line), line).toBe(true);
  }
  for (const line of ["[D]", "[#]", "C G", "Chorus", "[Chorus] C G"]) {
    expect(isSectionLine(line), line).toBe(false);
  }
});
