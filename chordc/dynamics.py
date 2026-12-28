"""Dynamics (``!pp`` .. ``!sfz``; SPEC 1.1): bold italic under their bar."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .marks import MarkRow

NAMES = ("pp", "p", "mp", "mf", "f", "ff", "sfz")


def draw(row: MarkRow) -> None:
    size = 14 * row.k
    free = row.left             # two on one chord stand side by side
    for spot in row.spots:
        name = spot.mark.name
        if name not in NAMES:
            continue
        width = row.layout._text_width(name, "dynamic", size)
        x = spot.end if spot.mark.after else spot.x
        x = max(min(x, row.right - width), free)
        row.add("text", x, row.bottom + size, lane="below", text=name,
                font="dynamic", size=size)
        free = x + width + 5 * row.k
