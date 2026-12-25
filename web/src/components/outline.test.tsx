import { act, fireEvent, render, screen } from "@testing-library/react";
import { barCount, duplicateSection, findSections, moveSection } from "../lib/outline";
import * as store from "../app/store";
import { Outline } from "./Outline";

const CHART = `---
title: Harbour Lights
---
# chordc: {"nns": false}

= Verse
C G
# build
<= Lift
F
+ Chorus  all in
<<<
: not a heading
>>>
Am F

[Bridge]
Dm G
`;

const titles = (source: string) => findSections(source).map((s) => s.title);

it("finds headings, not text blocks, and counts their bars", () => {
  expect(titles(CHART)).toEqual(["Verse", "Lift", "Chorus", "Bridge"]);
  expect(titles("= Intro\n<= A\nC\n")).toEqual(["Intro"]);
  const rows = [{ line: 7, bars: 2 }, { line: 10, bars: 1 }, { line: 15, bars: 2 }];
  expect(findSections(CHART).map((s) => barCount(s, rows))).toEqual([2, 1, 2, 0]);
});

it("moves a section with its lead comment, leaving page breaks and spacing in place", () => {
  const moved = moveSection(CHART, 1, 1)!;
  expect(moved).toContain("= Verse\nC G\n= Chorus  all in\n<<<\n: not a heading\n>>>\nAm F\n+\n# build\n<= Lift\nF\n\n[Bridge]");
  const swapped = moveSection("= A\nC\n\n+ B\nD\n", 1, -1)!;
  expect(swapped).toBe("= B\nD\n\n+ A\nC\n");
  expect(moveSection(swapped, 0, 1)).toBe("= A\nC\n\n+ B\nD\n");
  // The last section has no blank line after it; the gap stays between the two.
  expect(moveSection(": A\nC\n\n: B\nD", 0, 1)).toBe(": B\nD\n\n: A\nC");
  expect(moveSection(CHART, 0, -1)).toBeNull();
});

it("duplicates without a second page break", () => {
  expect(duplicateSection("= A\nC\n\n+ B\nD\n", 1)).toBe("= A\nC\n\n+ B\nD\n\n= B\nD\n");
  expect(duplicateSection(": A\nC", 0)).toBe(": A\nC\n: A\nC");
});

it("keeps one section per label and leaves text blocks and digit titles readable", () => {
  expect(titles("<= 9\n= Verse\nC\n")).toEqual(["Verse"]);
  expect(titles("= A\n<<< x >>>\n= in the block\n>>>\n= B\n")).toEqual(["A", "B"]);
  // `+ 2nd` would be a chord line, and `+ add` inside a block is just text.
  expect(moveSection("= 2nd Verse\nC\n+ Out\n<<<\n+ add shaker\n>>>\n", 1, -1)).toBe(
    "= Out\n<<<\n+ add shaker\n>>>\n+\n= 2nd Verse\nC\n",
  );
});

it("opens on Ctrl+Shift+O, filters, moves, duplicates and jumps", () => {
  vi.useFakeTimers();
  let source = "= Verse\nC G\n\n= Chorus\nF\n";
  const jumpToLine = vi.fn();
  const editor = () => ({
    activeTab: { source }, activeLine: 1, outOfDate: false, compileNow: vi.fn(), jumpToLine,
    compile: { rows: [{ line: 2, bars: 2 }, { line: 5, bars: 1 }] },
    editorRef: { current: null }, setSource: (next: string) => { source = next; view.rerender(<Outline />); },
  });
  vi.spyOn(store, "useEditor").mockImplementation(() => editor() as never);
  const view = render(<Outline />);
  fireEvent.keyDown(window, { key: "O", ctrlKey: true, shiftKey: true });
  const filter = screen.getByRole("searchbox");
  expect(filter).toHaveFocus();
  expect(screen.getByRole("dialog")).toHaveTextContent("Verse2 bars");
  expect(screen.getByRole("dialog")).toHaveTextContent("Chorus1 bar");

  fireEvent.keyDown(filter, { key: "ArrowDown", altKey: true });
  expect(source).toBe("= Chorus\nF\n\n= Verse\nC G\n");
  fireEvent.keyDown(filter, { key: "d", ctrlKey: true });
  expect(source).toBe("= Chorus\nF\n\n= Verse\nC G\n\n= Verse\nC G\n");

  fireEvent.change(filter, { target: { value: "cho" } });
  fireEvent.keyDown(filter, { key: "Enter" });
  act(() => void vi.runAllTimers());
  expect(jumpToLine).toHaveBeenCalledWith(1);
  expect(screen.queryByRole("dialog", { hidden: false })).toBeNull();
  vi.useRealTimers();
});

it("lists an @ line as a section of its own, apart from the one above", () => {
  const source = ": Verse\nC\n@Chorus +2\n= Coda\nG";
  expect(titles(source)).toEqual(["Verse", "Chorus +2", "Coda"]);
  expect(barCount(findSections(source)[0], [{ line: 2, bars: 1 }, { line: 3, bars: 8 }])).toBe(1);
});
