import { describe, expect, it } from "vitest";
import { sanitizeOptions } from "./compileOptions";
import { partChoices } from "./parts";

describe("player lines", () => {
  it("lists each part a chart names once", () => {
    const source = "&Drums half-time\nC F\n&keys,bass pad only\n&drums out\n- & then some\n";
    expect(partChoices(source, "")).toEqual(
      [["", "None"], ["drums", "Drums"], ["keys", "Keys"], ["bass", "Bass"], ["all", "All parts"]]);
  });

  it("reads a colon and lists all only once", () => {
    expect(partChoices("&drums: out\n&all tacet\n", "").map(([value]) => value)).toEqual(["", "drums", "all"]);
  });

  it("offers nothing without parts, but keeps a chosen one selectable", () => {
    expect(partChoices("C F\n", "")).toEqual([]);
    expect(partChoices("C F\n", "horns").map(([value]) => value)).toEqual(["", "horns", "all"]);
  });

  it("sends no part when none is chosen", () => {
    expect(sanitizeOptions({ part: "" })).toEqual({});
  });
});
