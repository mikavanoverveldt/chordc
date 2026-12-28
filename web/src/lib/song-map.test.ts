import { expect, it } from "vitest";
import { INSERT_GROUPS } from "./featureInserts";
import { applyFrontMatter, parseFrontMatter } from "./frontmatter";

it("offers the song map as a front-matter insert that round-trips", () => {
  const item = INSERT_GROUPS.flatMap((group) => group.items).find((entry) => entry.id === "song-map")!;
  expect(item.text.startsWith("map:")).toBe(true);
  const source = applyFrontMatter("C G\n", { map: "I, Verse 1, C x2" });
  expect(parseFrontMatter(source).fields.map).toBe("I, Verse 1, C x2");
});
