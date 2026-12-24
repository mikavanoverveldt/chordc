"""Written-pitch parts for Bb, Eb and F instruments.

Notes move by the instrument's interval (the letter as well as the semitones),
so a sharp fourth stays a sharp fourth.  The whole chart switches to the
enharmonic neighbour when that gives the written key fewer accidentals
(Eb instrument on a chart in E: Db, not C#).
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Optional

from .chord import Chord, note_to_pc, pc_to_name

__all__ = ["INSTRUMENTS", "Part"]

#: instrument -> (header name, semitones above concert, letters above concert)
INSTRUMENTS = {"bb": ("Bb", 2, 1), "eb": ("Eb", 9, 5), "f": ("F", 7, 4)}

_LETTERS = "CDEFGAB"
_FIFTHS = {"F": -1, "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5}
_KEY_RE = re.compile(r"([A-H][#b\u266f\u266d]?)\s*(m(?!aj|ix)|-)?")


class Part:
    def __init__(self, instrument: str, concert_key: str = "",
                 prefer_flats: Optional[bool] = None, german: bool = False):
        self.name, self.semitones, self.steps = INSTRUMENTS[instrument]
        #: ``--sharps`` / ``--flats``: spell by pitch instead of by interval
        self.prefer_flats = prefer_flats
        match = _KEY_RE.match(concert_key)
        if match:
            tonic, minor = match.groups()
            if german:
                tonic = {"H": "B", "B": "Bb"}.get(tonic, tonic)

            def signature(steps: int) -> int:
                letter, acc = self._move(tonic, steps)
                if abs(acc) > 1:
                    return 99
                return abs(_FIFTHS[letter] + 7 * acc - (3 if minor else 0))

            # the plain interval wins a tie (F# rather than Gb)
            self.steps = min((self.steps, self.steps + 1, self.steps - 1),
                             key=signature)

    def _move(self, name: str, steps: int) -> tuple[str, int]:
        if name[0] == "H":      # accepted as B even without german reading
            name = "B" + name[1:]
        letter = _LETTERS[(_LETTERS.index(name[0]) + steps) % 7]
        acc = note_to_pc(name) + self.semitones - note_to_pc(letter)
        return letter, (acc + 6) % 12 - 6

    def note(self, name: str, shift: int = 0) -> str:
        """The written name of an international concert note name."""
        letter, acc = self._move(name, self.steps + shift)
        written = letter + ("#" * acc if acc > 0 else "b" * -acc)
        # players would rather not read double accidentals, E#, B#, Cb or Fb
        if (self.prefer_flats is not None or abs(acc) > 1
                or written in ("E#", "B#", "Cb", "Fb")):
            flats = acc < 0 if self.prefer_flats is None else self.prefer_flats
            return pc_to_name(note_to_pc(name) + self.semitones, flats)
        return written

    def chord(self, chord: Chord) -> Chord:
        if chord.nc:
            return chord
        root = chord.root and self.note(chord.root)
        shift = 0
        if root and chord.bass:
            # a respelled root takes its bass along: E/G#, not E/Ab
            shift = (_LETTERS.index(root[0])
                     - _LETTERS.index(self._move(chord.root, self.steps)[0]))
        return replace(chord, root=root,
                       bass=chord.bass and self.note(chord.bass, shift))
