/** Sound for the reading features: chord symbols to MIDI notes, and a small synth for them. */

const LETTERS: Record<string, number> = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11, H: 11 };

const pitchClass = (letter: string, accidentals: string) =>
  [...accidentals].reduce((pc, sign) => pc + (sign === "#" ? 1 : -1), LETTERS[letter.toUpperCase()] + 12) % 12;

/** The lowest note of this pitch class at or above `floor`. */
const above = (pc: number, floor: number) => floor + ((((pc - floor) % 12) + 12) % 12);

/** One piece of what follows the root. "miaj" is what minor style "mi" prints for "maj". */
const TOKEN =
  /(?<maj>maj|Maj|MAJ|miaj|minaj|j|M|\^)(?<majDegree>13|11|9|7)?|(?<minor>min|mi|m|-)|(?<dim7>dim7|o7)|(?<dim>dim|o)|(?<half>ø7?)|(?<aug>aug|\+)|(?<sus>sus[24]?)|(?<alt>alt)|add(?<addSign>[#b]?)(?<add>13|11|9|7|6|5|4|2)|(?<sixNine>\/9)|(?<sign>[#b]?)(?<degree>13|11|9|7|6|5|4|2)/y;

/** Semitones above the root. */
const DEGREE: Record<string, number> = { 2: 14, 4: 17, 5: 7, 6: 9, 7: 10, 9: 14, 11: 17, 13: 21 };
const shift = (sign: string) => (sign === "#" ? 1 : sign === "b" ? -1 : 0);

/**
 * The MIDI notes of a chord symbol as the app prints it (any spelling style, international
 * note names): a bass note around C3, then the chord around middle C. Empty for N.C. and
 * anything that is not a chord; only the bass for "/G". Nashville numbers are not read.
 */
export function chordNotes(symbol: string): number[] {
  let text = symbol.replace(/♭/g, "b").replace(/♯/g, "#").replace(/[♮\s?']/g, "");
  if (text.startsWith("(") && text.endsWith(")")) text = text.slice(1, -1); // optional chord
  const slash = /\/([A-Ha-h])([#b]*)$/.exec(text);
  const body = slash ? text.slice(0, slash.index) : text;
  const low = slash && above(pitchClass(slash[1], slash[2]), 40);
  if (body === "" || body === "*") return low === null ? [] : [low];
  const root = /^([A-Ha-h])([#b]*)/.exec(body);
  if (!root) return [];
  const suffix = body
    .slice(root[0].length)
    .replace(/[(),]/g, "")
    .replace(/°/g, "o")
    .replace(/[Δ∆△]/g, "^")
    .replace(/(\d)-(?=5|9|11|13)/g, "$1b")
    .replace(/(\d)\+(?=5|9|11)/g, "$1#");

  // A lower-case root is the "a = A minor" spelling.
  let third: number | null = root[1] === root[1].toLowerCase() ? 3 : 4;
  let fifth = 7;
  let seventh: number | null = null;
  const added = new Set<number>(); // sixths and tensions

  const extend = (degree: string, sign: string, first: boolean) => {
    if (degree === "5") {
      if (sign) fifth = 7 + shift(sign);
      else if (first) third = null; // power chord
    } else if ((degree === "2" || degree === "4") && first && !sign) {
      third = degree === "2" ? 2 : 5;
    } else if (degree === "7") {
      seventh ??= 10 + shift(sign);
    } else {
      // A plain 9, 11 or 13 brings the seventh along, except on a sixth chord.
      if (!sign && Number(degree) > 7 && !added.has(9)) {
        seventh ??= 10;
        if (degree !== "9") added.add(14);
        if (degree === "11" && third === 4) third = null;
      }
      added.add(DEGREE[degree] + shift(sign));
    }
  };

  for (let at = 0; at < suffix.length; at = TOKEN.lastIndex) {
    TOKEN.lastIndex = at;
    const part = TOKEN.exec(suffix)?.groups;
    if (!part) return [];
    if (part.maj) {
      // The triangle alone means maj7; "maj" alone is the plain triad.
      if (part.maj === "^" || part.majDegree) seventh = 11;
      if (part.majDegree) extend(part.majDegree, "", false);
    } else if (part.minor) third = 3;
    else if (part.dim || part.dim7 || part.half) {
      third = 3;
      fifth = 6;
      if (part.dim7) seventh = 9;
      if (part.half) seventh = 10;
    } else if (part.aug) fifth = 8;
    else if (part.sus) third = part.sus === "sus2" ? 2 : 5;
    else if (part.alt) {
      seventh = 10;
      fifth = 8;
      added.add(15);
    } else if (part.add) added.add(DEGREE[part.add] + shift(part.addSign));
    else if (part.sixNine) added.add(14);
    else extend(part.degree, part.sign, at === 0);
  }

  // With tensions on a seventh chord the bass has the root, and a plain fifth says little.
  const full = added.size > 0 && seventh !== null;
  const tones = [
    full && !slash ? null : 0,
    third,
    full && fifth === 7 ? null : fifth,
    seventh,
  ].filter((step) => step !== null);
  const pc = pitchClass(root[1], root[2]);
  const chord = tones.map((step) => above((pc + step) % 12, 55));
  const top = Math.max(...chord);
  const upper = [...chord, ...[...added].map((step) => above((pc + step) % 12, top + 1))];
  return [low ?? above(pc, 40), ...[...new Set(upper)].sort((a, b) => a - b)];
}

// -- synth ------------------------------------------------------------

let context: AudioContext | undefined;
/** Everything plays into this; `stopAll` fades it out and the next sound gets a new one. */
let bus: GainNode | undefined;
const sounding = new Set<OscillatorNode>();

/**
 * The one AudioContext, made on first use; null where there is no Web Audio. Browsers only
 * let it sound after a user gesture, so call this in the click or key press that starts it.
 */
export function audioContext(): AudioContext | null {
  if (!context) {
    const Context =
      window.AudioContext ?? (window as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!Context) return null;
    try {
      context = new Context();
    } catch {
      return null;
    }
  }
  if (context.state !== "running") void context.resume().catch(() => {});
  return context;
}

/** One oscillator with a quick attack that dies away. */
function tone(ctx: AudioContext, type: OscillatorType, frequency: number, start: number, peak: number, seconds: number) {
  if (!bus) {
    bus = ctx.createGain();
    bus.gain.value = 0.8;
    bus.connect(ctx.destination);
  }
  const oscillator = ctx.createOscillator();
  const gain = ctx.createGain();
  oscillator.type = type;
  oscillator.frequency.value = frequency;
  gain.gain.setValueAtTime(0, start);
  gain.gain.linearRampToValueAtTime(peak, start + 0.005);
  gain.gain.exponentialRampToValueAtTime(0.001, start + seconds);
  oscillator.connect(gain);
  gain.connect(bus);
  oscillator.start(start);
  oscillator.stop(start + seconds + 0.02);
  sounding.add(oscillator);
  oscillator.onended = () => {
    sounding.delete(oscillator);
    gain.disconnect();
  };
}

/** A soft electric piano, lightly rolled. `when` is in the context's time; past means now. */
export function playChord(notes: number[], when = 0, seconds = 1.6) {
  const ctx = audioContext();
  if (!ctx) return;
  const start = Math.max(when, ctx.currentTime);
  notes.forEach((note, index) => {
    const frequency = 440 * 2 ** ((note - 69) / 12);
    const at = start + index * 0.012;
    tone(ctx, "triangle", frequency, at, 0.14, seconds);
    tone(ctx, "sine", frequency * 2, at, 0.03, seconds / 4); // the tine
  });
}

/** A metronome tick; the accented one is higher and louder. */
export function click(when = 0, accent = false) {
  const ctx = audioContext();
  if (!ctx) return;
  tone(ctx, "sine", accent ? 1760 : 1175, Math.max(when, ctx.currentTime), accent ? 0.5 : 0.3, 0.05);
}

/** Silences what is sounding and drops what is still scheduled. */
export function stopAll() {
  if (!context || !bus) return;
  const old = bus;
  bus = undefined;
  const now = context.currentTime;
  old.gain.setTargetAtTime(0, now, 0.015);
  sounding.forEach((oscillator) => oscillator.stop(now + 0.1));
  sounding.clear();
  setTimeout(() => old.disconnect(), 200);
}

/** Gives the audio device back; the next sound makes a new context. */
export function closeAudio() {
  const closing = context;
  if (!closing) return;
  stopAll();
  context = undefined;
  setTimeout(() => void closing.close().catch(() => {}), 200); // after the fade
}
