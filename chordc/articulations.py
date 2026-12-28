"""``!accent !marcato !stacc !stop !choke``: engraved marks over a chord."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .marks import MarkRow

#: polygons in points at size M, centred on x = 0, standing on y = 0.
#: In stacking order, nearest the chord first; None is the staccato dot.
_SHAPES = {
    "stacc": None,
    "accent": [[(-7, -8), (7, -4.6), (7, -3.4), (-7, 0), (-7, -1.5),
                (3.6, -4), (-7, -6.5)]],
    "marcato": [[(-5, 0), (-0.9, -11), (0.9, -11), (5, 0), (2.2, 0),
                 (-0.7, -8), (-3.8, 0)]],
    "stop": [[(-6, 0), (-2, -12), (0.6, -12), (-3.4, 0)],       # caesura
             [(-0.6, 0), (3.4, -12), (6, -12), (2, 0)]],
    "choke": [[(-1.2, 0), (-1.2, -3.8), (-5, -3.8), (-5, -6.2),  # plus
               (-1.2, -6.2), (-1.2, -10), (1.2, -10), (1.2, -6.2),
               (5, -6.2), (5, -3.8), (1.2, -3.8), (1.2, 0)]],
}
NAMES = tuple(_SHAPES)


def draw(row: "MarkRow") -> None:
    """Centred over the chord; several on one chord stack upwards."""
    k = row.k
    chords: dict = {}
    for spot in row.spots:
        if spot.mark.name in _SHAPES:
            chords.setdefault((spot.x, spot.end), set()).add(spot.mark.name)
    for (x, end), names in chords.items():
        cx, foot = (x + end) / 2.0, row.top - 2.0 * k
        meta = {"stack": x}     # lifted on its own, not with the whole row
        for name in (n for n in NAMES if n in names):
            shape = _SHAPES[name]
            if shape is None:
                r = 2.4 * k
                row.add("circle", cx, foot - r, width=r, height=r,
                        fill=True, line_width=0, meta=meta)
                foot -= 2 * r + 3.0 * k
                continue
            contours = [[(cx + px * k, foot + py * k) for px, py in c]
                        for c in shape]
            points = [p for c in contours for p in c]
            row.add("path", min(p[0] for p in points),
                    min(p[1] for p in points), points=contours, fill=True,
                    meta=meta)
            foot = min(p[1] for p in points) - 3.0 * k
