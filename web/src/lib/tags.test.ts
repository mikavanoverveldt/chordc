import { chartTags, editTags, splitTags, tagCompletions, rememberTags } from "./tags";

const CHART = "---\ntitle: Porch Light\ntags: wedding, swing # Saturdays\n---\n\nC G\n";

it("reads tags the way the server does", () => {
  expect(splitTags("['a b', \"c\"], #d, A B, C# # note")).toEqual(["a b", "c", "d", "C#"]);
  expect(chartTags("# from the jam\n---\ntags: x\n---\nC\n")).toEqual(["x"]);
});

it("changes only the tags line, keeping its comment and CRLF", () => {
  const crlf = CHART.replace(/\n/g, "\r\n");
  expect(editTags(crlf, ["slow"], ["SWING"])).toBe(
    crlf.replace("wedding, swing", "wedding, slow"),
  );
  expect(editTags(CHART, ["Wedding"], ["jazz"])).toBe(CHART);
});

it("adds a block where there is none, and removes it again", () => {
  const added = editTags("# mine\nC G\n", ["jam"], []);
  expect(added).toBe("---\ntags: jam\n---\n\n# mine\nC G\n");
  expect(editTags(added, [], ["jam"])).toBe("# mine\nC G\n");
});

it("never makes a second front-matter block behind a leading comment", () => {
  const chart = "# mine\n---\ntitle: T\n---\nC\n";
  expect(editTags(chart, ["jam"], [])).toBe("# mine\n---\ntitle: T\ntags: jam\n---\nC\n");
});

it("folds duplicate tags lines into the one the parser reads", () => {
  expect(editTags("---\ntags: old\nkey: C\ntags: new\n---\nC\n", ["more"], [])).toBe(
    "---\nkey: C\ntags: new, more\n---\nC\n",
  );
});

it("completes only on a tags line, leaving out the tags already there", () => {
  rememberTags(["jam", "swing", "wedding"]);
  expect(tagCompletions("title: j")).toBeNull();
  expect(tagCompletions("tags: swing, w")).toEqual(["jam", "wedding"]);
});
