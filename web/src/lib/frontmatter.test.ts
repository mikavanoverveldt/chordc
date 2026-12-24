import { applyFrontMatter, parseFrontMatter, setFrontMatter } from "./frontmatter";

describe("front matter", () => {
  const source = "---\ntitle: Song\nartist: Me\nkey: C\n---\n\nC G\n";

  it("parses the leading block without touching the body", () => {
    const fm = parseFrontMatter(source);
    expect(fm.present).toBe(true);
    expect(fm.fields).toEqual({ title: "Song", artist: "Me", key: "C" });
    expect(fm.start).toBe(0);
    expect(fm.end).toBe(4);
    expect(source.slice(fm.bodyStart)).toBe("\nC G\n");
  });

  it("reports a missing or unterminated block", () => {
    expect(parseFrontMatter("C G\n").present).toBe(false);
    expect(parseFrontMatter("---\ntitle: x\n").present).toBe(false);
  });

  it("updates a key in place and inserts new keys before the closing fence", () => {
    const updated = setFrontMatter(source, { key: "D", capo: "2" });
    expect(updated).toBe(
      "---\ntitle: Song\nartist: Me\nkey: D\ncapo: 2\n---\n\nC G\n",
    );
  });

  it("creates a block when none exists", () => {
    const updated = applyFrontMatter("C G\n", { title: "New", artist: "" });
    expect(updated).toBe("---\ntitle: New\n---\n\nC G\n");
    expect(applyFrontMatter("C G\n", { title: "" })).toBe("C G\n");
  });

  it("leaves comments, unknown keys, duplicates, quoting and spacing intact", () => {
    const rich = [
      "---",
      "title: Old",
      "# keep this comment",
      "mood: warm",
      "key: C",
      "key: D",
      "artist: 'Me'   ",
      "---",
      "",
      "C G",
    ].join("\n");
    const updated = applyFrontMatter(rich, { title: "New" });
    expect(updated).toBe(rich.replace("title: Old", "title: New"));
    expect(updated).toContain("# keep this comment");
    expect(updated).toContain("mood: warm");
    expect(updated).toContain("key: C\nkey: D");
    expect(updated).toContain("artist: 'Me'   ");
  });

  it("only rewrites the first duplicate and can clear every occurrence", () => {
    const rich = "---\ntitle: x\nkey: C\n# note\nkey: D\n---\nC G";
    const edited = applyFrontMatter(rich, { key: "E" });
    expect(edited).toContain("key: E\n# note\nkey: D");
    const cleared = applyFrontMatter(rich, { key: "" });
    expect(cleared).toBe("---\ntitle: x\n# note\n---\nC G");
  });

  it("keeps the quote style of a value that is edited", () => {
    const quoted = "---\ntitle: \"Old\"\nartist: 'Me'\n---\nC G";
    expect(parseFrontMatter(quoted).fields).toEqual({ title: "Old", artist: "Me" });
    expect(applyFrontMatter(quoted, { title: "New" })).toContain('title: "New"');
    expect(applyFrontMatter(quoted, { artist: "You" })).toContain("artist: 'You'");
    // Unchanged values are not rewritten, even when they are quoted.
    expect(applyFrontMatter(quoted, { title: "Old" })).toBe(quoted);
  });

  it("preserves inline comments and values that contain colons", () => {
    const chart = "---\ntitle: Old # working\ntime: 4/4\nurl: https://x.test/a:b\n---\nC";
    const updated = applyFrontMatter(chart, {
      title: "New",
      url: "https://y.test/c:d",
    });
    expect(updated).toContain("title: New # working");
    expect(updated).toContain("url: https://y.test/c:d");
    expect(updated).toContain("time: 4/4");
  });

  it("keeps CRLF endings for edits and inserted lines", () => {
    const chart =
      "---\r\ntitle: Old\r\n# note\r\nkey: C\r\n---\r\n\r\nC G\r\n";
    const updated = applyFrontMatter(chart, { title: "New", tempo: "90" });
    expect(updated).toBe(
      "---\r\ntitle: New\r\n# note\r\nkey: C\r\ntempo: 90\r\n---\r\n\r\nC G\r\n",
    );
  });

  it("does not add an empty trailing space to an existing empty field", () => {
    const chart = "---\nartist:   \n---\nC";
    expect(applyFrontMatter(chart, { title: "X" })).toBe(
      "---\nartist:   \ntitle: X\n---\nC",
    );
  });

  it("quotes values that would otherwise start a comment or YAML construct", () => {
    expect(applyFrontMatter("C", { title: "# loud" })).toContain('title: "# loud"');
    expect(applyFrontMatter("C", { artist: "Me #1" })).toContain(
      'artist: "Me #1"',
    );
  });
});
