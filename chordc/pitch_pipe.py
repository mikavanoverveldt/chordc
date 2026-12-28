"""Starting note: what the viewer sounds when the key name is pressed.

``start: E4`` in the front matter is a concert pitch (C4 is middle C; no
octave means 4).  It moves with transposition, never with capo shapes.
"""

from __future__ import annotations

import re
from typing import Optional

from .chord import note_to_pc, pc_to_name

_START_RE = re.compile(r"^([A-Ha-h])([#b\u266f\u266d]{0,2})([0-8])?$")
_MINOR_RE = re.compile(r"(?:[mM]in|m(?![a-z])|-|(?i:dor|aeo|phr))")
_NATURALS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11, "H": 11}


def start_midi(value: str, german: bool = False) -> Optional[int]:
    """MIDI number of a note such as ``E4`` or ``Bb``; None if it is not one."""
    match = _START_RE.match(value.strip())
    if not match:
        return None
    letter, signs, octave = match.groups()
    letter = letter.upper()
    midi = 12 * (int(octave or 4) + 1) + _NATURALS[letter]
    midi += sum(1 if sign in "#\u266f" else -1 for sign in signs)
    if german and letter == "B" and not signs:
        midi -= 1
    return midi


def _name(midi: int, prefer_flats: bool, german: bool) -> str:
    return f"{pc_to_name(midi % 12, prefer_flats, german)}{midi // 12 - 1}"


def shift_start(value: str, semitones: int, prefer_flats: Optional[bool],
                german: bool = False) -> str:
    """Transpose a ``start:`` value in source text; anything else is kept."""
    midi = start_midi(value, german)
    if midi is None or not semitones:
        return value
    if prefer_flats is None:
        prefer_flats = semitones < 0
    return _name(midi + semitones, prefer_flats, german)


def pitch_metadata(lay, key: Optional[str]) -> dict[str, str]:
    """Sounding pitches of a laid-out chart, for the viewer.

    ``tonic`` is the chord of ``key`` in international note names;
    ``start_midi``/``start_name`` come from the front matter.
    """
    german = lay.s.german_read()
    # capo shapes move the printed chords, not what the band hears
    shift = lay.transpose + (lay.capo if lay.capo_shapes else 0)
    found: dict[str, str] = {}
    match = re.match(r"\s*([A-Ha-h][#b\u266f\u266d\u266e]{0,2})\s*(.*)",
                     key or "")
    if match:
        tonic, mode = match.groups()
        pc = note_to_pc(tonic[0].upper() + tonic[1:], german)
        minor = _MINOR_RE.match(mode)          # not "maj" or "mixolydian"
        found["tonic"] = pc_to_name(pc + shift) + ("m" if minor else "")
    midi = start_midi(lay.doc.start, german)
    if midi is not None:
        flats = lay.key_prefer_flats
        if flats is None:
            flats = shift < 0 or (not shift and "b" in lay.doc.start[1:])
        found["start_midi"] = str(midi + shift)
        found["start_name"] = _name(midi + shift, flats,
                                    lay.s.german_write())
    return found
