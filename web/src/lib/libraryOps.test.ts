import { describe, expect, it } from "vitest";
import type { LibraryChart } from "../api/types";
import { api } from "../api/client";
import { duplicateLibraryFiles, libraryFileFromPath, sectionLabel, visibleCharts, type SortState } from "./libraryOps";

function chart(path: string, extra: Partial<LibraryChart> = {}): LibraryChart {
  return {
    path, name: path, title: path, artist: "", key: "", capo: null, pages: 1,
    warnings: 0, errors: 0, lyrics: false, edited: 0, size: 0, folder: "",
    status: "clean", ...extra,
  };
}

const byTitle: SortState = { field: "title", direction: "asc" };
const charts = [
  chart("b.txt", { title: "Blues", key: "E", edited: 3, folder: "jazz" }),
  chart("a.txt", { title: "Anthem", key: "C", edited: 1, lyrics: true }),
  chart("c.txt", { title: "Coda", artist: "Band", key: "C", edited: 2, pages: 3 }),
];
const titles = (rows: LibraryChart[]) => rows.map((row) => row.title);

describe("visibleCharts", () => {
  it("ignores accents", () => {
    const noel = [chart("n.txt", { title: "Café Noël" })];
    expect(titles(visibleCharts(noel, [], { kind: "all" }, "any", "cafe noel", byTitle)))
      .toEqual(["Café Noël"]);
  });

  it("filters by section, key and query", () => {
    expect(titles(visibleCharts(charts, [], { kind: "all" }, "any", "", byTitle)))
      .toEqual(["Anthem", "Blues", "Coda"]);
    expect(titles(visibleCharts(charts, [charts[2]], { kind: "recent" }, "any", "", byTitle)))
      .toEqual(["Coda"]);
    expect(titles(visibleCharts(charts, [], { kind: "lyrics" }, "any", "", byTitle)))
      .toEqual(["Anthem"]);
    expect(titles(visibleCharts(charts, [], { kind: "folder", path: "jazz" }, "any", "", byTitle)))
      .toEqual(["Blues"]);
    expect(titles(visibleCharts(charts, [], { kind: "all" }, "C", "", byTitle)))
      .toEqual(["Anthem", "Coda"]);
    expect(titles(visibleCharts(charts, [], { kind: "all" }, "any", " band ", byTitle)))
      .toEqual(["Coda"]);
  });

  it("sorts by the chosen field and falls back to the title", () => {
    const sorted = (sort: SortState) =>
      titles(visibleCharts(charts, [], { kind: "all" }, "any", "", sort));
    expect(sorted({ field: "edited", direction: "desc" })).toEqual(["Blues", "Coda", "Anthem"]);
    expect(sorted({ field: "pages", direction: "desc" })).toEqual(["Coda", "Anthem", "Blues"]);
    expect(sorted({ field: "key", direction: "asc" })).toEqual(["Anthem", "Coda", "Blues"]);
  });

  it("does not reorder the input array", () => {
    const input = [...charts];
    visibleCharts(input, [], { kind: "all" }, "any", "", byTitle);
    expect(input).toEqual(charts);
  });
});

describe("compilation sections", () => {
  const books = [{ id: "1", name: "Gig", charts: ["c.txt", "b.txt"], copies: [] }];
  const section = { kind: "compilation" as const, id: "1" };

  it("shows the members, wherever they live, with key filter and sort", () => {
    expect(titles(visibleCharts(charts, [], section, "any", "", byTitle, books)))
      .toEqual(["Blues", "Coda"]);
    expect(titles(visibleCharts(charts, [], section, "C", "", byTitle, books)))
      .toEqual(["Coda"]);
    expect(visibleCharts(charts, [], { ...section, id: "gone" }, "any", "", byTitle, books))
      .toEqual([]);
  });

  it("is named after the compilation", () => {
    expect(sectionLabel(section, [], books)).toBe("Gig");
  });
});

describe("sectionLabel", () => {
  it("names a section as the sidebar does", () => {
    const folders = [{ path: "sets/sat", name: "sat" }];
    expect(sectionLabel({ kind: "all" }, folders)).toBe("All charts");
    expect(sectionLabel({ kind: "recent" }, folders)).toBe("Recent");
    expect(sectionLabel({ kind: "lyrics" }, folders)).toBe("Lyrics pages");
    expect(sectionLabel({ kind: "folder", path: "sets/sat" }, folders)).toBe("sat");
  });
});

it("gives a duplicate its own title", async () => {
  vi.spyOn(api, "readFile").mockResolvedValue({ source: "---\ntitle: Freight Train\n---\nC\n" } as never);
  const create = vi.spyOn(api, "create").mockResolvedValue({} as never);
  const taken = new Set(["t.txt"]);
  await duplicateLibraryFiles([libraryFileFromPath("t.txt")], taken);
  await duplicateLibraryFiles([libraryFileFromPath("t.txt")], taken);
  expect(create.mock.calls.map(([, source]) => source!.split("\n")[1]))
    .toEqual(["title: Freight Train (copy)", "title: Freight Train (copy 2)"]);
  vi.restoreAllMocks();
});
