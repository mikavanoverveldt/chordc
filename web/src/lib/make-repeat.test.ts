import { makeRepeat, unrollRepeat, wrapSelection, type RepeatEdit } from "./makeRepeat";

const apply = (source: string, edit: RepeatEdit | null) =>
  edit && source.slice(0, edit.from) + edit.insert + source.slice(edit.to);
const make = (source: string) => apply(source, makeRepeat(source, 0, source.length));
const unroll = (source: string, at = 0, to = source.length) => apply(source, unrollRepeat(source, at, to));

it("collapses identical rows and row groups, and writes them out again", () => {
  const song = ": Verse\nC G  Am F\n\nC G Am F\nDm G\n: Chorus\n  F C\n  G C_C7\n  F C\n  G C_C7\n";
  const short = ": Verse\n( C G  Am F ) x2\nDm G\n: Chorus\n  ( F C\n    G C_C7 ) x2\n";
  expect(make(song)).toBe(short);
  expect(unroll(short)).toBe(": Verse\nC G  Am F\nC G  Am F\nDm G\n: Chorus\n  F C\n  G C_C7\n  F C\n  G C_C7\n");
});

it("takes the grouping that covers the most rows", () => {
  expect(make("A\nA\nB\nA\nA\nB")).toBe("( A\n  A\n  B ) x2");
  expect(make("A\nA\nA\nA")).toBe("( A ) x4");
});

it("leaves alone everything that is not a repeated chord row", () => {
  for (const source of [
    "- la la\n- la la", "La la love you\nLa la love you", "[Chorus]\n[Chorus]", "fine\nfine",
    "TAB\nTAB", "1. C G\n1. C G", "(C G) x2\n(C G) x2", "C G # hm\nC G # hm", "C G\nAm F",
    "<<<\nC G\nC G\n>>>", "---\ntitle: A\nA\nA\n---\n",
  ]) expect(make(source), source).toBeNull();
  // No selection, nothing to collapse.
  expect(makeRepeat("C\nC", 0, 0)).toBeNull();
});

it("unrolls in place, keeping what surrounds the group", () => {
  expect(unroll("Am (C(add9) G) 3x F")).toBe("Am C(add9) G C(add9) G C(add9) G F");
  expect(unroll("|: C G :|\n")).toBe("C G\nC G\n");
  expect(unroll("$ ( C G\nAm F ) fine")).toBe("$ C G\nAm F\nC G\nAm F fine");
  expect(unroll("( ( C ) x2 G )", 4, 4)).toBe("( C C G )");
  // Text, comments and endings are not unrolled.
  expect(unroll("- (softly)\n# ( C )\n( C 1. G 2. F )")).toBeNull();
  // Only the repeats in the selection.
  expect(unroll("( C ) x2\n( G ) x2", 9, 9)).toBe("( C ) x2\nG\nG");
});

it("wraps a selection in parentheses, spaced on chord lines", () => {
  const wrap = (source: string, from: number, to: number) => apply(source, wrapSelection(source, from, to));
  expect(wrap("C G\nAm F\n", 0, 9)).toBe("( C G\nAm F )\n");
  expect(wrap("- oh yes", 2, 8)).toBe("- (oh yes)");
  expect(wrap("Cadd9", 1, 5)).toBe("C(add9)");
  expect(wrapSelection("C  G", 1, 3)).toBeNull();
});

it("never turns lyrics, signs or endings into something else", () => {
  for (const source of [
    "come home\ncome home", "coda\ncoda", "C G coda\nC G coda", "Chorus\nChorus",
    "( C\nG\nG\nF ) x2", "1. C G\nAm F\nAm F", "( C 1. G ) 2. F\nAm\nAm",
  ]) expect(make(source), source).toBeNull();
  expect(make("1. C\n: Outro\nAm\nAm")).toBe("1. C\n: Outro\n( Am ) x2");
  expect(make("Gmaj7 D/F# Bbsus4_Eb\nGmaj7 D/F# Bbsus4_Eb")).toBe("( Gmaj7 D/F# Bbsus4_Eb ) x2");
  expect(unroll("( C segno G ) x2")).toBeNull();
  // ``%2`` would reach back to other bars.
  expect(make("Dm\nAm\nAm\n%2")).toBeNull();
  expect(unroll("( Am ) x2\n%2")).toBeNull();
  expect(unroll("( C G # twice\n) F")).toBeNull();
  expect(apply("C G # hm", wrapSelection("C G # hm", 0, 8))).toBe("( C G ) # hm");
});
