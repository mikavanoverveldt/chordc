"""Propose a ``key:`` for a chart that has none, from the chords it plays."""

from __future__ import annotations

from collections import Counter
from itertools import takewhile
from typing import Optional

from .chord import note_to_pc, pc_to_name
from .inline_lyrics import LyricLine
from .parser import ChordRow, Document

#: (semitones above the tonic, triad) -> how well the chord belongs to the key
_FITS = {
    "": {  # major
        (0, "maj"): 1, (2, "min"): 1, (4, "min"): 1, (5, "maj"): 1,
        (7, "maj"): 1, (9, "min"): 1, (11, "dim"): 1,
        # borrowed chords and secondary dominants
        (10, "maj"): .6, (5, "min"): .5, (2, "maj"): .5, (4, "maj"): .4,
        (8, "maj"): .3, (3, "maj"): .3,
    },
    "m": {  # minor, with the harmonic V and the dorian IV
        (0, "min"): 1, (2, "dim"): 1, (3, "maj"): 1, (5, "min"): 1,
        (7, "min"): 1, (7, "maj"): 1, (8, "maj"): 1, (10, "maj"): 1,
        (5, "maj"): .5, (11, "dim"): .5,
    },
}

#: how a key is spelled when the chart never plays its tonic
_FLAT_KEYS = {"": {1, 3, 8, 10}, "m": {3, 10}}


def _triad(chord) -> Optional[str]:
    """``maj``, ``min``, ``dim``; ``None`` for sus and power chords."""
    if chord.quality in ("maj", "min"):
        return chord.quality
    if chord.quality in ("dim", "hdim"):
        return "dim"
    return "maj" if chord.quality == "aug" else None


def guess_key(doc: Document, german: bool = False) -> Optional[dict]:
    """``{"key", "confidence"[, "other"]}``, or ``None`` without chords.

    ``confidence`` is ``"sure"``, ``"likely"`` or ``"unsure"``; ``other`` is
    the runner-up, given when not sure.
    """
    rows = [b for b in doc.blocks if isinstance(b, ChordRow)]
    if not any(r.bars for r in rows):   # a song sheet: chords over words
        rows = [b for b in doc.blocks if isinstance(b, LyricLine)]
    # a ``[A]`` line above the first chords already says it
    first_row = next((r for r in rows if isinstance(r, LyricLine) or r.bars),
                     None)
    if first_row is not None and first_row.key:
        return {"key": first_row.key, "confidence": "sure"}
    # ``key:`` is the opening key: stop at a later ``[D]`` key change
    chords = [chord for row in takewhile(lambda r: not r.key, rows)
              for chord in (row.chords if isinstance(row, LyricLine) else
                            [i.chord for bar in row.bars for i in bar.items])
              if chord is not None and chord.root
              and chord.root[0] in "ABCDEFG"]
    if not chords:
        return None
    played = [(note_to_pc(c.root), _triad(c), c.suffix) for c in chords]

    def score(tonic: int, mode: str) -> float:
        fits = _FITS[mode]
        home = "min" if mode else "maj"

        def fit(pc: int, triad: Optional[str]) -> float:
            step = (pc - tonic) % 12
            if triad is None:       # sus, power: only the root speaks
                return .8 * max((v for (s, _), v in fits.items() if s == step),
                                default=0)
            return fits.get((step, triad), 0)

        def is_home(chord) -> bool:
            return chord[0] == tonic and chord[1] in (home, None)

        total = sum(fit(pc, triad) for pc, triad, _ in played) / len(played)
        total += .12 * is_home(played[0]) + .18 * is_home(played[-1])
        total += .2 * sum(map(is_home, played)) / len(played)
        # a plain dominant seventh points at the chord a fifth below
        if any(pc == (tonic + 7) % 12 and triad == "maj" and suffix == "7"
               for pc, triad, suffix in played):
            total += .1
        return total

    ranked = sorted(((score(t, m), t, m) for m in ("", "m") for t in range(12)),
                    key=lambda r: -r[0])

    def name(tonic: int, mode: str) -> str:
        spelled = Counter(c.root for c in chords if note_to_pc(c.root) == tonic)
        flats = (any(s in spelled.most_common(1)[0][0] for s in "b\u266d")
                 if spelled else tonic in _FLAT_KEYS[mode])
        return pc_to_name(tonic, flats, german) + mode

    (best, tonic, mode), (second, tonic2, mode2) = ranked[:2]
    margin = best - second
    fitting = sum(((pc - tonic) % 12, triad or "maj") in _FITS[mode]
                  for pc, triad, _ in played) / len(played)
    confidence = "unsure"
    # power and sus chords alone cannot tell major from minor
    if (len({p[:2] for p in played}) >= 3 and margin >= .05
            and any(triad for _, triad, _ in played)):
        confidence = "sure" if margin >= .15 and fitting >= .85 else "likely"
    result = {"key": name(tonic, mode), "confidence": confidence}
    if confidence != "sure":
        result["other"] = name(tonic2, mode2)
    return result
