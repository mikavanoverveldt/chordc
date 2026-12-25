"""Bass diagrams (``--diagram-dict bass|bass5``): chord tones on the neck,
marked R 3 5 7, one note each as a one-octave arpeggio."""

from __future__ import annotations

import re
from functools import lru_cache
from itertools import product
from typing import Optional

from .chord import AUG, DIM, HDIM, MINOR, POWER, SUS, note_to_pc, parse_chord
from .diagrams import Diagram, parse_frets

#: open strings as MIDI numbers, low to high
TUNINGS = {"bass": (28, 33, 38, 43), "bass5": (23, 28, 33, 38, 43)}


def _tones(chord) -> list[tuple[int, str]]:
    """``(semitones above the root, label)`` of root, third, fifth, seventh
    (or sixth); sus chords show their 2 or 4, extensions are left out."""
    s = chord.suffix
    core = re.sub(r"add[#b]?\d+|/9|\([^)]*\)|[#b]\d+", "", s)
    out = [(0, "R")]
    if "sus2" in s or s == "2":
        out.append((2, "2"))
    elif "sus" in s or s == "4":
        out.append((5, "4"))
    elif chord.quality in (MINOR, HDIM, DIM):
        out.append((3, "3"))
    elif chord.quality != POWER:
        out.append((4, "3"))
    if chord.quality in (DIM, HDIM) or "b5" in s:
        out.append((6, "5"))
    elif chord.quality == AUG or "#5" in s:
        out.append((8, "5"))
    elif "alt" not in s:
        out.append((7, "5"))
    if "dim7" in s:
        out.append((9, "7"))
    elif "6" in core:
        out.append((9, "6"))
    elif re.search(r"maj(7|9|11|13)", core):
        out.append((11, "7"))
    elif "alt" in s or re.search(r"7|9|11|13", core):
        out.append((10, "7"))
    return out


@lru_cache(maxsize=1024)
def _shape(opens: tuple, low_pc: int, steps: tuple) -> tuple:
    """``(string, fret)`` per step: the tightest hand position, low on the
    neck, rising from string to string."""
    best = None
    for start, open_ in enumerate(opens):
        first = (low_pc - open_) % 12
        options = [[(start, first)]]
        for step in steps[1:]:
            pitch = open_ + first + step
            options.append([(i, pitch - o) for i, o in enumerate(opens)
                            if i >= start and 0 <= pitch - o <= 14])
        for combo in product(*options):
            strings = [i for i, _f in combo]
            fretted = [f for _i, f in combo if f] or [0]
            span = max(fretted) - min(fretted)
            if span > 4 or strings != sorted(strings):
                continue
            cost = (span * 3 + max(fretted) + start
                    + sum(1 for _i, f in combo if not f), combo)
            if best is None or cost < best:
                best = cost
    return best[1] if best else ()


def arpeggio(dictionary: str, chord) -> Optional[Diagram]:
    """The chord's tones on the neck, its slash note (if any) lowest."""
    if chord is None or not chord.root or chord.nc or chord.blank:
        return None
    root = note_to_pc(chord.root)
    low = note_to_pc(chord.bass) if chord.bass else root
    notes = {(root + step - low) % 12: label for step, label in _tones(chord)}
    notes.setdefault(0, "/")            # a slash note outside the chord
    steps = tuple(sorted(notes))
    opens = TUNINGS[dictionary]
    dots = tuple((i, f, notes[step]) for (i, f), step
                 in zip(_shape(opens, low, steps), steps))
    if not dots:
        return None
    frets = ["x"] * len(opens)
    for i, f, _label in reversed(dots):
        frets[i] = format(f, "x")
    return Diagram(name=chord.text(), frets="".join(frets), dots=dots)


def defined(name: str, frets: str, fingering: Optional[str],
            chord) -> Optional[Diagram]:
    """A ``//`` definition as a bass diagram, its chord tones marked; ``None``
    for a shape that is not 4 or 5 strings (a guitar definition)."""
    opens = TUNINGS.get({4: "bass", 5: "bass5"}.get(len(frets)))
    if opens is None:
        return None
    labels = {}
    if chord is not None and chord.root:
        root = note_to_pc(chord.root)
        labels = {(root + step) % 12: label for step, label in _tones(chord)}
        if chord.bass:
            labels.setdefault(note_to_pc(chord.bass), "/")
    dots = tuple(
        (i, f, "x" if f is None else labels.get((opens[i] + f) % 12, ""))
        for i, f in enumerate(parse_frets(frets)))
    return Diagram(name=name, frets=frets, fingering=fingering, dots=dots)


def row_diagram(settings, name: str, d) -> Optional[Diagram]:
    """A ``//`` row entry that has a definition; its chord is only its name."""
    if settings.diagram_dict not in TUNINGS:
        return Diagram(name=name, frets=d.frets, fingering=d.fingering)
    chord = parse_chord(name.rstrip("'") or name, settings.german_read())
    return defined(name, d.frets, d.fingering, chord) \
        or arpeggio(settings.diagram_dict, chord)
