import { chordNotes, click, closeAudio, playChord, stopAll } from "./audio";

const NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];
/** Bass first, then the other note names from low to high. */
const names = (symbol: string) => chordNotes(symbol).map((note) => NAMES[note % 12]).join(" ");
const sorted = (symbol: string) => names(symbol).split(" ").slice(1).sort();

it.each([
  ["C", "C E G"],
  ["Am", "A C E"],
  ["G7", "B D F G"],
  ["Cmaj7", "B C E G"],
  ["Cmaj", "B C E G"],
  ["C6", "A C E G"],
  ["C6/9", "A C D E G"],
  ["Cadd9", "C D E G"],
  ["C9", "Bb D E"],
  ["C13", "A Bb D E"],
  ["C11", "Bb D F"],
  ["C7b9", "Bb C# E"],
  ["C7#9", "Bb Eb E"],
  ["C7alt", "Ab Bb E Eb"],
  ["Csus4", "C F G"],
  ["C2", "C D G"],
  ["C5", "C G"],
  ["Caug", "Ab C E"],
  ["Cdim7", "A C Eb F#"],
  ["Cm7b5", "Bb C Eb F#"],
  ["Cm(maj7)", "B C Eb G"],
  ["B", "B Eb F#"],
  ["H", "B Eb F#"],
])("%s", (symbol, upper) => {
  expect(sorted(symbol)).toEqual(upper.split(" ").sort());
});

it("reads every printed spelling as the same chord", () => {
  for (const [plain, ...others] of [
    ["Am7", "A-7", "Ami7", "Amin7", "a7"],
    ["Cmaj7", "C△", "C△7", "CM7", "Cj7", "Cmiaj7", "Cminaj7"],
    ["Cmaj9", "C△9"],
    ["Bbm7b5", "B♭ø7", "B♭-7♭5", "B♭m7(♭5)"],
    ["F#dim7", "F♯°7"],
    ["Cadd9", "C(add9)"],
    ["D", "(D)", "D?", "D'"],
  ]) {
    for (const other of others) expect(chordNotes(other), other).toEqual(chordNotes(plain));
  }
});

it("puts the bass low and the chord around middle C", () => {
  expect(chordNotes("C")).toEqual([48, 55, 60, 64]);
  expect(chordNotes("D/F#")[0] % 12).toBe(6);
  expect(sorted("D/F#")).toEqual(["A", "D", "F#"]);
  expect(chordNotes("/G")).toEqual([43]);
  for (const symbol of ["E13", "Ebmaj9/Bb", "B7#9"]) {
    const [bass, ...upper] = chordNotes(symbol);
    expect(bass).toBeGreaterThanOrEqual(40);
    expect(bass).toBeLessThan(52);
    expect(Math.min(...upper)).toBeGreaterThanOrEqual(55);
    expect(Math.max(...upper)).toBeLessThan(91);
  }
});

it("has no notes for what is not a chord", () => {
  for (const symbol of ["", "N.C.", "NC", "*", "Chorus", "Gmuch", "1m", "x2"]) {
    expect(chordNotes(symbol), symbol).toEqual([]);
  }
});

it("does nothing without Web Audio", () => {
  expect(() => {
    playChord([60]);
    click(0, true);
    stopAll();
    closeAudio();
  }).not.toThrow();
});

it("stops what is scheduled, and makes a new context after closing", () => {
  const stops: number[] = [];
  let made = 0;
  const param = () => ({ value: 0, setValueAtTime() {}, linearRampToValueAtTime() {}, exponentialRampToValueAtTime() {}, setTargetAtTime() {} });
  const node = () => ({ connect() {}, disconnect() {}, gain: param() });
  vi.stubGlobal(
    "AudioContext",
    class {
      state = "running";
      currentTime = 2;
      destination = {};
      constructor() {
        made++;
      }
      createGain = node;
      createOscillator = () => ({ ...node(), frequency: param(), start() {}, stop: (at: number) => stops.push(at) });
      close = async () => {};
    },
  );
  click(10);
  expect(stops).toEqual([10.07]);
  stopAll();
  expect(stops[1]).toBeCloseTo(2.1);
  stopAll();
  expect(stops).toHaveLength(2);
  closeAudio();
  click();
  expect(made).toBe(2);
  closeAudio();
  vi.unstubAllGlobals();
});
