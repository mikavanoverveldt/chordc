"""Transposing instruments: the sheet in the written key of a Bb, Eb or F part."""

from __future__ import annotations

import re
from dataclasses import replace

from .chord import _GERMAN_READ, _GERMAN_WRITE, note_to_pc, pc_to_name

__all__ = ["INSTRUMENTS", "apply"]

#: written = concert + (semitones, note letters): M2, M6, P5
INSTRUMENTS = {"Bb": (2, 1), "Eb": (9, 5), "F": (7, 4)}

_LETTERS = "CDEFGAB"


def apply(lay, instrument, base) -> None:
    """Turn a not yet run ``Layout`` into ``instrument``'s part.

    ``base`` is the key the chart is written in (concert), if it has one.
    """
    if not instrument:
        return
    lay.concert_key = lay.sheet_key(base) if base else ""
    lay.instrument = instrument
    lay.transpose += INSTRUMENTS[instrument][0]
    lay.show_diagrams = False       # guitar shapes are no use to a horn
    if lay.nns:                     # the numbers stay what they were
        lay.key_pc = (lay.key_pc + INSTRUMENTS[instrument][0]) % 12
    match = re.match("\\s*([A-Ha-h][#b\u266f\u266d]?)(.*)", base or "")
    if not match or lay.prefer_flats is not None:
        return                      # no readable key, or one spelling asked for

    # spell by the written key's signature, not by the concert key's
    german = lay.s.german_read()
    tonic, mode = match.groups()
    tonic = tonic[0].upper() + tonic[1:]
    if german:
        tonic = _GERMAN_READ.get(tonic, tonic)
    pc = (note_to_pc(tonic) + lay.transpose) % 12
    # "m", "min", "minor", "-"; not "maj", "M" or "mixolydian"
    minor = bool(re.match(r"\s*(-|m(?!aj|ix)|(?i:min))", mode))
    major_pc = (pc + 3) % 12 if minor else pc
    flats = major_pc in (1, 3, 5, 8, 10) or (minor and major_pc == 6)
    step = _LETTERS.index(pc_to_name(pc, flats)[0]) - _LETTERS.index(tonic[0])
    lay.key_prefer_flats = None if major_pc == 0 else flats
    lay.respell = _Respell(lay.transpose, step, flats, german)


class _Respell:
    """Moves notes by an interval: so many semitones and so many letters."""

    def __init__(self, semitones, step, flats, german):
        self.semitones, self.step = semitones, step
        self.flats, self.german = flats, german

    def _move(self, name: str) -> str:
        """An international note name, moved."""
        pc = (note_to_pc(name) + self.semitones) % 12
        letter = _LETTERS[(_LETTERS.index(name[0].upper()) + self.step) % 7]
        accidental = (pc - note_to_pc(letter) + 6) % 12 - 6
        spelled = letter + {-1: "b", 0: "", 1: "#"}.get(accidental, "?")
        # double accidentals, E#, Fb and the like: take the plain name
        if "?" in spelled or spelled in ("E#", "B#", "Cb", "Fb"):
            return pc_to_name(pc, self.flats)
        return spelled

    def note(self, name: str) -> str:
        """A ``[D]`` note in free text, read and written as the chart does."""
        if not self.german:
            return self._move(name)
        moved = self._move(_GERMAN_READ.get(name, name))
        return _GERMAN_WRITE.get(moved, moved)

    def chord(self, chord):
        if chord.nc:
            return chord
        root = chord.root if chord.blank else self._move(chord.root)
        bass = self._move(chord.bass) if chord.bass else None
        return replace(chord, root=root, bass=bass)
