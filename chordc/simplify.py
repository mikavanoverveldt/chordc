"""Beginner chords (``--simplify``): reduce a symbol to its triad or seventh."""

from __future__ import annotations

import re
from dataclasses import replace

from .chord import AUG, DIM, HDIM, MAJOR, MINOR, POWER, SUS, Chord

__all__ = ["LEVELS", "simplify_chord"]

#: ``""`` = chords as written
LEVELS = ("", "triads", "sevenths")


def _suffix(chord: Chord, sevenths: bool) -> tuple[str, str]:
    """``(quality, suffix)`` of the simpler chord."""
    quality, old = chord.quality, chord.suffix
    # "add9" and "(9)" are added tones, and so is the 9 of a "6/9"
    rest = re.sub(r"(add|\()(9|11|13)\)?", "", old)
    seventh = sevenths and ("7" in rest or "6" not in rest and any(
        n in rest for n in ("9", "11", "13", "alt")))
    major_seventh = "maj" in old
    if quality == POWER:
        return quality, "5"
    if quality == HDIM:
        return (HDIM, "m7b5") if sevenths else (DIM, "dim")
    if quality == DIM:
        return quality, "dim7" if seventh and not major_seventh else "dim"
    if quality == MINOR:
        if "b5" in old:                       # Cm7(b5), Cmb5
            return (HDIM, "m7b5") if seventh else (DIM, "dim")
        return quality, ("mmaj7" if major_seventh else "m7") if seventh else "m"
    # nothing to drop: "Caug" stays as written, and so does "Cmaj" / "C△"
    if old in ("aug", "+") or (sevenths and old == "maj"):
        return quality, old
    number = ("maj7" if major_seventh else "7") if seventh else ""
    if quality == AUG or "#5" in old:
        return AUG, "+" + number
    sus = next((s for s in ("sus2", "sus4", "sus") if s in old), "")
    if not sus and old[:1] in ("2", "4"):     # "A2", "D4"
        sus = old[:1]
    return (SUS if quality == SUS else MAJOR), number + sus


def simplify_chord(chord: Chord, level: str) -> Chord:
    """``chord`` as a beginner would play it.

    ``triads`` keeps major, minor, diminished, augmented, sus and power
    chords and drops the slash bass; ``sevenths`` also keeps the seventh
    (``C9`` = ``C7``) and the bass.  An unchanged chord is returned as is.
    """
    if not level or chord.nc:
        return chord
    bass = chord.bass if level == "sevenths" else None
    if chord.blank:
        return chord if bass == chord.bass else replace(chord, bass=None)
    quality, suffix = _suffix(chord, level == "sevenths")
    if suffix == chord.suffix and bass == chord.bass:
        return chord
    # voicing marks name a shape of the full chord
    return replace(chord, quality=quality, suffix=suffix, bass=bass, marks=0)
