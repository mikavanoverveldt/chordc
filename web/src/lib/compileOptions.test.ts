import { describe, expect, it } from "vitest";
import { compileRequestBody, sanitizeOptions } from "./compileOptions";

describe("sanitizeOptions", () => {
  it("omits inherit values instead of sending empty strings", () => {
    expect(sanitizeOptions({ title: undefined, key: null, artist: "", kicker: "" })).toEqual({});
  });

  it("keeps real overrides and unknown keys", () => {
    expect(sanitizeOptions({ transpose: 2, future_option: "x" })).toEqual({
      transpose: 2,
      future_option: "x",
    });
  });

  it("builds the exact request body", () => {
    expect(compileRequestBody("C G", { transpose: 2, artist: "" })).toEqual({
      source: "C G",
      options: { transpose: 2 },
    });
  });
});
