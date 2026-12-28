import { describe, expect, it } from "vitest";
import { applyFrontMatter } from "../lib/frontmatter";
import { DEFAULT_PREFERENCES, normalizePreferences } from "../preferences/schema";
import { NEW_CHART } from "./tabs";

describe("new chart", () => {
  it("has title, artist and an empty key, and no made-up chords", () => {
    expect(applyFrontMatter(NEW_CHART, { title: "Song" }))
      .toBe("---\ntitle: Song\nartist:\nkey:\n---\n\n: Verse\n");
  });

  it("starts in the DM Sans app font, unless another was saved", () => {
    expect(DEFAULT_PREFERENCES.appFont).toBe("dm-sans");
    expect(normalizePreferences({ appFont: "system" }).preferences.appFont).toBe("system");
  });
});
