import { describe, expect, it } from "vitest";
import { convert, degreeInsert, diatonicChord, parseKey, type Conversion } from "./degrees";

const chord = (key: string, degree: number, seventh = false) => diatonicChord(parseKey(key)!, degree, seventh);
const scale = (key: string, seventh = false) => [1, 2, 3, 4, 5, 6, 7].map((n) => chord(key, n, seventh)).join(" ");

function run(source: string, target: Conversion, from = 0, to = source.length) {
  let out = source;
  for (const change of [...convert(source, from, to, target).changes].reverse()) {
    out = out.slice(0, change.from) + change.insert + out.slice(change.to);
  }
  return out;
}
const inKey = (key: string, body: string) => `---\nkey: ${key}\n---\n${body}`;

describe("degrees", () => {
  it("spells diatonic chords for the key, major and minor", () => {
    expect(scale("F#")).toBe("F# G#m A#m B C# D#m E#dim");
    expect(scale("Bb", true)).toBe("Bbmaj7 Cm7 Dm7 Ebmaj7 F7 Gm7 Am7b5");
    expect(scale("Dm")).toBe("Dm Edim F Gm Am Bb C");
  });

  it("converts chords over words and alternates, not marks or reprints", () => {
    expect(run(inKey("C", "~ [C]Go [G/B]a[Am]way\nC {Em7_A7} !f !D\n@A"), "numbers")).toBe(
      inKey("C", "~ [1]Go [5/7]a[6m]way\n1 {3m7_67} !f !D\n@A"),
    );
  });

  it("converts numbers and Roman numerals to chords", () => {
    expect(run(inKey("G", "1 5 6m 4"), "chords")).toBe(inKey("G", "G D Em C"));
    expect(run(inKey("G", "I V vi IV"), "chords")).toBe(inKey("G", "G D Em C"));
    expect(run(inKey("C", "ii7 V7 Imaj7 vii° viiø7 bVII 1/3 #4"), "chords")).toBe(
      inKey("C", "Dm7 G7 Cmaj7 Bdim Bm7b5 Bb C/E F#"),
    );
    expect(run(inKey("C", "1 #4 5"), "chords")).toBe(inKey("C", "C F# G"));
  });

  it("goes there and back, keeping spelling", () => {
    const chords = inKey("Bb", "Bb Dm7 E/G# Ebmaj7 Cm7b5 Adim F7sus4 Gm(add9)");
    const numbers = run(chords, "numbers");
    expect(numbers).toBe(inKey("Bb", "1 3m7 ♯4/♯6 4maj7 2m7b5 7dim 57sus4 6m(add9)"));
    expect(run(numbers, "chords")).toBe(chords);
    const roman = run(chords, "roman");
    expect(roman).toBe(inKey("Bb", "I iii7 ♯IV/♯VI IVmaj7 iiø7 vii° V7sus4 vi(add9)"));
    expect(run(roman, "chords")).toBe(chords);
  });

  it("touches only chord lines and leaves chart syntax alone", () => {
    const source = [
      ": Verse 1",
      "- take 5 and 4 more",
      "# 1 4 5",
      "I will find 4 of them",
      "1. ( 1 _ 4, ) x2 2. <5 \"play 4\" %2 3:4 r4 p1 6m. D.C. al coda # then 4",
    ].join("\n");
    expect(run(source, "chords")).toBe(
      source.replace("1. ( 1 _ 4, ) x2 2. <5", "1. ( C _ F, ) x2 2. <G").replace("p1 6m.", "p1 Am."),
    );
  });

  it("converts only what is selected, in the key in force there", () => {
    expect(run("1 4 5", "chords", 2, 3)).toBe("1 F 5");
    expect(run(inKey("C", "1\n[A]\n1"), "chords")).toBe(inKey("C", "C\n[A]\nA"));
    expect(convert("1", 0, 1, "chords").noKey).toBe(true);
    expect(convert("C G", 0, 3, "chords").changes).toEqual([]);
  });

  it("spaces an inserted chord from its neighbours", () => {
    const source = inKey("E", "E");
    const end = source.length;
    expect(degreeInsert(source, end, end, 5, true)).toEqual({ text: " B7 ", noKey: false });
    expect(degreeInsert("( )", 2, 2, 4, false)).toEqual({ text: "F", noKey: true });
    expect(degreeInsert("C/", 2, 2, 5, false).text).toBe("G ");
  });

  it("reads a key with extra words the way --nns does", () => {
    expect(chord("G mixolydian", 4)).toBe("C");
    expect(chord("D minor", 1)).toBe("Dm");
    expect(chord("Bb major", 1)).toBe("Bb");
  });
});
