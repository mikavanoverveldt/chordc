import { describe, expect, it } from "vitest";
import { applyFrontMatter, FRONT_MATTER_FIELDS, parseFrontMatter } from "./frontmatter";

describe("copyright and CCLI fields", () => {
  it("are editable in Sheet options and round-trip", () => {
    expect(FRONT_MATTER_FIELDS.map(field => field.key)).toEqual(expect.arrayContaining(["copyright", "ccli"]));
    const source = applyFrontMatter("C G\n", { copyright: "2024 A # B", ccli: "77" });
    expect(parseFrontMatter(source).fields).toMatchObject({ copyright: "2024 A # B", ccli: "77" });
  });
});
