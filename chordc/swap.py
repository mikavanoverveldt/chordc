"""Substitutes for one chord of a chart: the editor's "Try another chord".

Textbook harmony only.  Every idea carries its reason and is spelled for the
key, which is guessed from the chords when the chart names none.
"""

from __future__ import annotations

import re
from typing import Optional

from . import api
from .chord import (DIM, HDIM, MINOR, POWER, Chord, note_to_pc, parse_chord,
                    pc_to_name)

__all__ = ["substitutes"]

_LETTERS = "CDEFGAB"
_ODD = ("B#", "E#", "Cb", "Fb")

#: suffixes we write -> (semitones above the root, why one would pick it)
_SHAPES = {
    "": ((0, 4, 7), "plain triad"),
    "6": ((0, 4, 7, 9), "added 6th"),
    "7": ((0, 4, 7, 10), "dominant 7th"),
    "maj7": ((0, 4, 7, 11), "major 7th"),
    "add9": ((0, 4, 7, 2), "added 9th"),
    "9": ((0, 4, 7, 10, 2), "9th"),
    "7b9": ((0, 4, 7, 10, 1), "flat 9th"),
    "13": ((0, 4, 7, 10, 9), "13th"),
    "sus4": ((0, 5, 7), "suspended 4th"),
    "sus2": ((0, 2, 7), "suspended 2nd"),
    "7sus4": ((0, 5, 7, 10), "7th, suspended 4th"),
    "m": ((0, 3, 7), "plain triad"),
    "m6": ((0, 3, 7, 9), "added 6th"),
    "m7": ((0, 3, 7, 10), "minor 7th"),
    "m9": ((0, 3, 7, 10, 2), "minor 9th"),
    "madd9": ((0, 3, 7, 2), "added 9th"),
    "dim": ((0, 3, 6), "plain triad"),
    "dim7": ((0, 3, 6, 9), "diminished 7th"),
    "m7b5": ((0, 3, 6, 10), "half-diminished"),
}
_COLOURS = {
    "maj": ("maj7", "add9", "6", "sus4", "sus2"),
    "dom": ("7", "9", "7b9", "13", "7sus4"),
    "min": ("m7", "m9", "madd9", "m6", "sus4", "sus2"),
    "sus": ("", "m", "7sus4", "add9"),
    "power": ("", "m", "sus2"),
    "dim": ("dim", "m7b5", "dim7"),
    "aug": ("",),
}


def _spell(ref: str, steps: int, semitones: int, keep=()) -> str:
    """The note ``steps`` letters and ``semitones`` above ``ref``; a double
    accidental or a Cb/E# that is not in ``keep`` is written plainly."""
    start = _LETTERS.index(ref[0].replace("H", "B"))
    letter = _LETTERS[(start + steps) % 7]
    pc = (note_to_pc(ref) + semitones) % 12
    diff = (pc - note_to_pc(letter) + 6) % 12 - 6
    name = letter + ("#" if diff > 0 else "b") * abs(diff)
    if name not in keep and (abs(diff) > 1 or name in _ODD):
        return pc_to_name(pc, diff < 0)
    return name


def _family(chord: Chord) -> str:
    if chord.quality == MINOR:
        return "min"
    if chord.quality in (DIM, HDIM):
        return "dim"
    if chord.quality == POWER:
        return "power"
    if "sus" in chord.suffix or chord.suffix in ("2", "4"):
        return "sus"
    if chord.suffix.startswith("+"):
        return "aug"
    return "dom" if re.match(r"7|9|11|13", chord.suffix) else "maj"


class _Key:
    def __init__(self, tonic: str, mode: str):
        self.mode, self.pc = mode, note_to_pc(tonic)
        self.table = api._MODES[mode]
        self.notes = [_spell(tonic, degree, step, _ODD)
                      for degree, step in enumerate(self.table["steps"])]
        self.tonic = self.notes[0]

    def degree(self, pc: int) -> Optional[int]:
        """Scale degree 0-6 of a pitch class; the raised 7th of minor counts."""
        step = (pc - self.pc) % 12
        if step in self.table["steps"]:
            return self.table["steps"].index(step)
        return 6 if self.mode == "minor" and step == 11 else None

    def fits(self, chord: Chord) -> bool:
        """Whether the key itself has this chord (harmonic V and vii too)."""
        pc = note_to_pc(chord.root)
        degree, family = self.degree(pc), _family(chord)
        if degree is None:
            return False
        if self.mode == "minor":
            if (pc - self.pc) % 12 == 11:
                return family == "dim"
            if degree == 4 and family in ("maj", "dom"):
                return not chord.suffix.startswith("maj")
        if family in ("sus", "power"):
            return True
        if family == "dom":
            return self.table["seventh"][degree] == "7"
        if chord.suffix.startswith("maj") and family == "maj":
            return self.table["seventh"][degree] == "maj7"
        return self.table["quality"][degree] == family

    def note(self, degree: int, semitones: int) -> str:
        return _spell(self.tonic, degree, semitones)

    def chord(self, degree: int, seventh: bool) -> tuple[str, str]:
        return (self.notes[degree],
                self.table["seventh" if seventh else "triad"][degree])


def _guess_key(chords: list) -> _Key:
    """The key most chords belong to, favouring one that opens or closes it."""
    def score(key: _Key) -> float:
        def home(chord: Chord) -> bool:
            minor = _family(chord) == "min"
            return (note_to_pc(chord.root) == key.pc
                    and minor == (key.mode == "minor"))
        # the last term settles F# against Gb by how the chart writes notes
        return (sum(key.fits(c) for c in chords)
                + 0.001 * sum(c.root in key.notes for c in chords)
                + 2.5 * home(chords[0]) + 2 * home(chords[-1]))

    majors = ("C", "G", "F", "D", "Bb", "A", "Eb", "E", "Ab", "B", "Db", "F#", "Gb", "C#")
    minors = ("A", "E", "D", "B", "G", "F#", "C", "C#", "F", "G#", "Bb", "Eb",
              "D#", "A#", "Ab")
    return max([_Key(t, "major") for t in majors]
               + [_Key(t, "minor") for t in minors], key=score)


def _ideas(chord: Chord, key: _Key, before: Optional[Chord],
           after: Optional[Chord]):
    """``(root, suffix, reason)`` in the order a player would try them."""
    root, pc = chord.root, note_to_pc(chord.root)
    family, degree, fits = _family(chord), key.degree(pc), key.fits(chord)
    seventh = bool(re.match(r"m?(maj)?(7|9|11|13)|dim7", chord.suffix))
    major_key = key.mode == "major"
    dominant = (family == "dom" or chord.suffix.startswith("7sus")
                or (family == "maj" and degree == 4
                    and not chord.suffix.startswith("maj")))

    if not fits and degree is not None:
        yield (*key.chord(degree, seventh), "the key's own chord")

    if family == "maj" and not dominant:
        yield _spell(root, 5, 9), "m7" if seventh else "m", "relative minor"
    elif family == "min":
        yield _spell(root, 2, 3), "maj7" if seventh else "", "relative major"

    if fits:
        groups = ([("tonic", (0, 2, 5)), ("subdominant", (3, 1)),
                   ("dominant", (4, 6))] if major_key else
                  [("tonic", (0, 2)), ("subdominant", (3, 1, 5))])
        for function, degrees in groups:
            if degree in degrees:
                for other in degrees:
                    if other != degree:
                        yield (*key.chord(other, seventh),
                               f"same function: {function}")
        if not major_key and dominant and degree == 4:
            yield (key.note(6, 11), "dim7" if seventh else "dim",
                   "same function: dominant")
        elif not major_key and degree == 6 and family == "dim":
            yield (key.notes[4], "7" if seventh else "",
                   "same function: dominant")

        # borrowed: (degree, semitones, triad, seventh) from the parallel key
        borrowed = []
        if major_key:
            iv, half = (3, 5, "m", "m7"), (1, 2, "dim", "m7b5")
            flat3, flat6 = (2, 3, "", "maj7"), (5, 8, "", "maj7")
            flat7 = (6, 10, "", "7")
            if degree in (0, 2, 5):
                borrowed = [flat6, flat3]
            elif degree in (1, 3):
                borrowed = ([half, iv] if degree == 1 else [iv, half]) + [
                    flat7, flat6]
            else:
                borrowed = [flat7, (4, 7, "m", "m7")]
        elif degree == 0:
            borrowed = [(0, 0, "", "maj7")]
        elif degree == 3:
            borrowed = [(3, 5, "", "7"), (1, 1, "", "maj7")]
        elif degree == 1:
            borrowed = [(1, 2, "m", "m7")]
        elif degree == 4:
            borrowed = [(4, 7, "m", "m7") if dominant else (4, 7, "", "7")]
        parallel = f"{key.tonic} {'minor' if major_key else 'major'}"
        for step, semitones, triad, with_seventh in borrowed:
            reason = f"borrowed from {parallel}"
            if major_key and step == 6 and dominant:
                reason = f"backdoor dominant, {reason}"
            elif not major_key and step == 4:
                reason = ("the natural minor v" if dominant
                          else "major V of the harmonic minor")
            elif not major_key and step == 1 and semitones == 1:
                reason = "Neapolitan, a half step above the tonic"
            yield (key.note(step, semitones),
                   with_seventh if seventh else triad, reason)

    if after and family != "dim" and _family(after) not in ("dim", "aug"):
        target = note_to_pc(after.root)
        if target != pc:
            kind = "dominant" if target == key.pc else "secondary dominant"
            minor = "m" if _family(after) == "min" else ""
            yield (_spell(after.root, 4, 7), "7",
                   f"{kind} into {after.root}{minor}, the next chord")
    if family in ("maj", "min") and degree not in (None, 4):
        target = key.degree(pc + 5)
        if (target is not None and (pc + 5 - key.pc) % 12 != 11
                and key.table["quality"][target] != "dim"):
            yield (root, "7", "secondary dominant of "
                   + "".join(key.chord(target, False)))

    if dominant:
        yield _spell(root, 4, 6), "7", f"tritone substitute for {root}7"
        second = _spell(root, 4, 7)
        if not (before and note_to_pc(before.root) == note_to_pc(second)):
            target = (pc + 5) % 12
            if after and note_to_pc(after.root) == target:
                minor = _family(after) == "min"
            else:
                home = key.degree(target)
                minor = (home is not None
                         and key.table["quality"][home] == "min")
            # "_" glues it to the dominant: both share the bar
            yield (second, ("m7b5" if minor else "m7") + "_",
                   "ii\u2013V: the ii first, in the same bar")

    colours = _COLOURS["dom" if dominant and family != "sus" else family]
    if dominant and family == "maj":        # a plain V also takes these
        colours += ("add9", "sus4", "sus2")
    plain = {"maj": "", "dom": "", "min": "m"}.get(family)
    if plain is not None and chord.suffix != plain:
        colours = (plain, *colours)
    # a chord of the key keeps to its notes; a chromatic one may go anywhere
    scale = {(key.pc + step) % 12 for step in key.table["steps"]}
    if not major_key and degree in (4, 6):
        scale.add((key.pc + 11) % 12)
    third = {"min": 3, "dim": 3, "maj": 4, "dom": 4, "aug": 4}.get(family, 0)
    fifth = {"dim": 6, "aug": 8}.get(family, 7)
    own = {pc, (pc + third) % 12, (pc + fifth) % 12}
    if family == "dom" and seventh:     # C7 in C is chromatic, its triad is not
        own.add((pc + 10) % 12)
    inside = own <= scale
    for suffix in colours:
        tones, reason = _SHAPES[suffix]
        if (not inside or suffix == plain
                or all((pc + t) % 12 in scale for t in tones)):
            yield root, suffix, reason


def _at(chords: list, line: int, column: int) -> Optional[int]:
    """Index of the chord under the cursor (or ending right at it)."""
    found = None
    for index, (row, col, text, _chord) in enumerate(chords):
        if row == line and col <= column <= col + len(text):
            found = index
    return found


def substitutes(source: str, line: int, column: int, *,
                german: bool = False, key: Optional[str] = None) -> dict:
    """Substitutes for the chord at ``line`` (from 1), ``column`` (from 0).

    ``start``/``end`` are the columns an item's ``chord`` replaces.
    """
    spans: list = []
    api._tokenize(source, spans, [])
    # not the spans' "col": on an indented chord line it skips the indent
    starts = api._line_offsets(source)
    chords = []
    for span in sorted(spans, key=lambda s: s["offset"]):
        if span["type"] == "chord":
            chord = parse_chord(span["text"], german=german)
            if chord is not None and chord.root:
                col = span["offset"] - starts[span["line"] - 1]
                chords.append((span["line"], col, span["text"], chord))
    at = _at(chords, line, column)
    if at is None:
        return {"ok": True, "chord": None, "items": []}
    _row, col, text, chord = chords[at]

    try:
        tonic, mode = api._split_key(key or "")
        if german:
            tonic = {"H": "B", "B": "Bb"}.get(tonic.capitalize(), tonic)
        home = _Key(tonic[0].upper() + tonic[1:], mode)
        guessed = False
    except ValueError:
        home, guessed = _guess_key([c[-1] for c in chords]), True

    def written(note: str) -> str:
        return Chord()._styled_note(note, german)

    before = chords[at - 1][-1] if at else None
    after = next((c for *_, c in chords[at + 1:]
                  if (c.root, c.suffix) != (chord.root, chord.suffix)), None)
    # keep the chart's own way of writing minor and optional chords
    marker = re.match(r"[A-Ha-h][#b\u266f\u266d]?(min|mi|-)", text)
    optional = "?" if text.endswith("?") else ""
    pc = note_to_pc(chord.root)
    now = "sus4" if chord.suffix == "sus" else chord.suffix

    items: list = []
    seen = {(pc, now)}
    for note, suffix, reason in _ideas(chord, home, before, after):
        glued = suffix.endswith("_")
        suffix = suffix.rstrip("_")
        what = (note_to_pc(note), suffix + ("_" if glued else ""))
        if what in seen:
            continue
        seen.add(what)
        symbol = written(note) + (
            marker.group(1) + suffix[1:]
            if marker and re.match(r"m(?!aj)", suffix) else suffix)
        if glued:
            symbol += "_" + text
        else:
            bass = chord.bass
            if (bass and note_to_pc(note) == pc and suffix in _SHAPES
                    and (note_to_pc(bass) - pc) % 12 in _SHAPES[suffix][0]):
                symbol += "/" + written(bass)
            symbol += optional
        # reasons name notes too: German charts read them as H and B
        reason = re.sub(r"\b[A-H][#b]?(?=m?7?\b| m(?:ajor|inor))",
                        lambda m: written(m.group(0)), reason)
        items.append({"chord": symbol, "reason": reason})

    name = written(home.tonic) + (" minor" if home.mode == "minor" else "")
    return {"ok": True, "chord": text, "line": line,
            "start": col, "end": col + len(text),
            "key": name, "guessed": guessed, "items": items}


def answer(app, data: dict) -> dict:
    """The ``/api/swap`` route, for whichever library ``app`` is open."""
    source = app._check_source(data.get("source", ""))
    settings, render = api._split_options(
        app._options(data.get("options")), app.base_settings)
    return substitutes(
        source, int(data.get("line") or 0), int(data.get("column") or 0),
        german=settings.german_read(),
        key=render.source_key or api._front_matter_key(source) or render.key)
