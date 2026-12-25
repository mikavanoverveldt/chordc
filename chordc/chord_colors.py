"""One colour per distinct chord (the ``color_chords`` setting, SPEC 5.4)."""

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache

from reportlab.lib.colors import toColor

from .chord import Chord

#: dark enough to read on white paper, neighbours far apart in hue
COLORS = ("#1259c3", "#c62828", "#2e7d32", "#8e24aa", "#b45309", "#00766c",
          "#c2185b", "#6d4c41", "#4527a0", "#5b6b00", "#546e7a", "#880e0e")


def chord_color(seen: dict, ch: Chord, canvas: str) -> str:
    """The colour of ``ch``, handed out in order of first appearance.

    ``seen`` is the sheet's chord -> index memory.  A#/Bb and ``(Am)``/``Am``
    are one chord; a slash bass makes another.  After the last colour they
    repeat.
    """
    name = replace(ch, optional=False).transposed(
        0, prefer_flats=True, german=False, force_spelling=True).text(None)
    color = COLORS[seen.setdefault(name, len(seen)) % len(COLORS)]
    return _lighten(color) if _is_dark(canvas) else color


@lru_cache(maxsize=32)        # toColor evaluates the string: once is enough
def _is_dark(canvas: str) -> bool:
    # read it as the PDF renderer does, so "black" and "#000" count too
    try:
        c = toColor(canvas)
    except ValueError:
        return False
    return 0.299 * c.red + 0.587 * c.green + 0.114 * c.blue < 0.5


def _lighten(color: str) -> str:
    return "#" + "".join(
        f"{round(v + (255 - v) * 0.55):02x}"
        for v in (int(color[i:i + 2], 16) for i in (1, 3, 5)))
