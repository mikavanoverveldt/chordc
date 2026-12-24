import { describeDraftAge, isBlankSource, shouldAutosaveToFile } from "./autosave";

describe("autosave rules", () => {
  const tab = { path: "song.txt", source: "C G", savedSource: "C G" };

  it("only saves dirty, named, non-blank tabs in file mode", () => {
    expect(shouldAutosaveToFile("file", { ...tab, savedSource: "C" })).toBe(true);
    expect(shouldAutosaveToFile("file", tab)).toBe(false);
    expect(shouldAutosaveToFile("draft", { ...tab, savedSource: "C" })).toBe(false);
    expect(shouldAutosaveToFile("off", { ...tab, savedSource: "C" })).toBe(false);
    expect(
      shouldAutosaveToFile("file", { ...tab, path: null, savedSource: "C" }),
    ).toBe(false);
    expect(
      shouldAutosaveToFile("file", { ...tab, source: "  \n\t", savedSource: "C" }),
    ).toBe(false);
  });

  it("treats whitespace-only documents as blank", () => {
    expect(isBlankSource("")).toBe(true);
    expect(isBlankSource(" \n\t\r\n")).toBe(true);
    expect(isBlankSource("---\ntitle: x\n---\n")).toBe(false);
  });

  it("formats relative draft ages", () => {
    const now = 1_700_000_000_000;
    expect(describeDraftAge(now, now)).toBe("just now");
    expect(describeDraftAge(now - 30_000, now)).toBe("just now");
    expect(describeDraftAge(now - 5 * 60_000, now)).toBe("5 min ago");
    expect(describeDraftAge(now - 3 * 3_600_000, now)).toBe("3 hr ago");
    expect(describeDraftAge(now - 26 * 3_600_000, now)).toBe("yesterday");
    expect(describeDraftAge(now - 4 * 86_400_000, now)).toBe("4 days ago");
  });
});
