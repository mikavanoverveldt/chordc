import { describe, expect, it } from "vitest";
import type { LibraryChart } from "../api/types";
import { searchMatcher } from "./librarySearch";

function chart(title: string, extra: Partial<LibraryChart>): LibraryChart {
  return {
    path: `${title}.txt`, name: title, title, artist: "", key: "", capo: null, tempo: "", pages: 1,
    warnings: 0, errors: 0, lyrics: false, edited: 0, size: 0, folder: "", status: "clean", ...extra,
  };
}

const charts = [
  chart("Harbour", { artist: "The Tide Menders", key: "G", tempo: "96", folder: "gigs/jazz", lyrics: true }),
  chart("Lantern", { artist: "Zoë Marsh", key: "Gm", capo: 3, tempo: "♩ = 132" }),
  chart("Re: Paper", { key: "B♭", capo: 0 }),
];
const found = (query: string) => charts.filter(searchMatcher(query)).map((item) => item.title);

describe("search operators", () => {
  it("filters by each operator", () => {
    expect(found("key:g")).toEqual(["Harbour"]);
    expect(found('key:"G minor"')).toEqual(["Lantern"]);
    expect(found("key:Bb")).toEqual(["Re: Paper"]);
    expect(found("key:G minor")).toEqual(["Lantern"]);
    expect(found("key: G")).toEqual(["Harbour"]);
    expect(found('artist:"tide mend')).toEqual(["Harbour"]);
    expect(found("Artist:“zoe marsh”")).toEqual(["Lantern"]);
    expect(found("capo:0")).toEqual(["Harbour", "Re: Paper"]);
    expect(found("capo:1-4")).toEqual(["Lantern"]);
    expect(found("tempo:90-120")).toEqual(["Harbour"]);
    expect(found("tempo:120-90")).toEqual(["Harbour"]);
    expect(found("tempo:100-")).toEqual(["Lantern"]);
    expect(found("folder:jazz")).toEqual(["Harbour"]);
    expect(found("has:lyrics")).toEqual(["Harbour"]);
    expect(found("has:horns")).toEqual([]);
  });

  it("combines operators with plain words", () => {
    expect(found("harb key:G folder:jazz")).toEqual(["Harbour"]);
    expect(found("lantern key:G")).toEqual([]);
    expect(found('capo:0 "tide menders"')).toEqual(["Harbour"]);
  });

  it("ignores a half-typed operator and keeps other colons as words", () => {
    expect(found("key:")).toHaveLength(3);
    expect(found("key: capo:3")).toEqual(["Lantern"]);
    expect(found("Re: Paper")).toEqual(["Re: Paper"]);
  });
});
