/** Where the editor's chord tools meet: they must read one key the same way. */
import { keyAt, diatonicChords } from "../editor/smartChords";
import { convert, degreeInsert } from "./degrees";

const german = "# mine\n---\nKey: B\n---\n\n";

it("completion, Alt+digit and conversion agree on a German key under a comment", () => {
  expect(keyAt(german, german)).toBe("B");
  expect(diatonicChords("B", true).slice(0, 5).map((chord) => chord.name)).toEqual(["B", "Cm", "Dm", "Eb", "F"]);
  expect(degreeInsert(german, german.length, german.length, 1, false, true).text).toBe("B ");
  const g = "---\nkey: G\n---\n\n";
  expect(degreeInsert(g, g.length, g.length, 3, false, true).text).toBe("Hm ");
});

it("reads and writes H and B in German charts", () => {
  const source = "---\nkey: G\n---\n\n1 3 4\n";
  const at = source.indexOf("1 3");
  const out = convert(source, at, source.length, "chords", true).changes.map((change) => change.insert);
  expect(out).toEqual(["G", "H", "C"]);
  const back = convert("---\nkey: G\n---\n\nH B\n", 0, 30, "numbers", true).changes.map((c) => c.insert);
  expect(back).toEqual(["3", "b3"]);
});

it("numbers a minor key's chords the way the sheet and the chord card do", () => {
  expect(diatonicChords("Am").find((chord) => chord.name === "C")?.degree).toBe("♭III");
});
