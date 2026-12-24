"""Guess the key of a chart that does not declare one, from its chords."""

from __future__ import annotations

from .chord import (AUG, DIM, HDIM, MAJOR, MINOR, FLAT_NAMES, SHARP_NAMES,
                    note_to_pc)
from .parser import ChordRow, Document

__all__ = ["suggest_keys"]

#: semitones above the tonic -> chord quality that belongs to the key
_DIATONIC = {
    False: {0: MAJOR, 2: MINOR, 4: MINOR, 5: MAJOR, 7: MAJOR, 9: MINOR,
            11: DIM},
    True: {0: MINOR, 2: DIM, 3: MAJOR, 5: MINOR, 7: MINOR, 8: MAJOR,
           10: MAJOR},
}
#: common visitors: ``(degree, quality)`` that barely argue against a key
_BORROWED = {
    False: {(10, MAJOR), (8, MAJOR), (3, MAJOR), (5, MINOR), (2, MAJOR),
            (4, MAJOR), (9, MAJOR)},
    True: {(7, MAJOR), (5, MAJOR), (0, MAJOR), (11, DIM), (2, MINOR)},
}
def _fit(degree: int, quality: str, minor: bool) -> float:
    home = _DIATONIC[minor].get(degree)
    if quality == HDIM:
        quality = DIM
    if quality == home:
        return 1.0
    if (degree, quality) in _BORROWED[minor]:
        return 0.5
    if quality not in (MAJOR, MINOR, DIM, AUG):     # sus, power: no third
        return 0.8 if home else 0.0
    return -0.5


def suggest_keys(doc: Document, german: bool = False,
                 count: int = 3) -> list[str]:
    """Up to ``count`` key names, likeliest first.

    Empty when the chart declares a key (front matter or a ``[A]`` line) or
    its chords are too few or too scattered to say anything.
    """
    rows = [b for b in doc.blocks if isinstance(b, ChordRow)]
    if doc.key or any(row.key for row in rows):
        return []
    chords = []                             # (pitch class, chord)
    for row in rows:
        for bar in row.bars:
            for item in bar.items:
                chord = item.chord
                if chord is not None and chord.root:
                    chords.append((note_to_pc(chord.root), chord))
    if len({pc for pc, _ in chords}) < 2:
        return []

    scored = []
    for tonic in range(12):
        for minor in (False, True):
            home = MINOR if minor else MAJOR
            fits = [_fit((pc - tonic) % 12, c.quality, minor)
                    for pc, c in chords]
            fit = sum(fits) / len(fits)
            # how much a chord sounds like home: the tonic in the right mode
            tonics = [pc == tonic and c.quality not in (DIM, HDIM, AUG)
                      and c.quality != (MAJOR if minor else MINOR)
                      for pc, c in chords]
            if fit < 0.6 or not any(tonics):
                continue
            # dominant resolving home (V-I, V-i)
            cadence = any(
                tonics[i + 1] and (pc - tonic) % 12 == 7 and c.quality != MINOR
                for i, (pc, c) in enumerate(chords[:-1]))
            score = (6 * fit + 2 * sum(tonics) / len(chords)
                     + 1.25 * (tonics[0] + tonics[-1]) + 0.5 * cadence)
            scored.append((score, tonic, home))
    scored.sort(key=lambda s: -s[0])
    return [_name(tonic, home == MINOR, chords, german)
            for _, tonic, home in scored[:count]]


def _name(tonic: int, minor: bool, chords: list, german: bool) -> str:
    """Spell the key the way the chart spells its tonic chord."""
    name = next(c.root for pc, c in chords if pc == tonic)
    if name not in SHARP_NAMES and name not in FLAT_NAMES:     # E#, Fb
        name = SHARP_NAMES[tonic]
    if german:
        name = {"B": "H", "Bb": "B"}.get(name, name)
    return name + ("m" if minor else "")
