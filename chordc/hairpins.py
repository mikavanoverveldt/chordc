"""Hairpins (``!<``, ``!>`` to ``!end``; SPEC 1.1): a wedge under the bars.

A hairpin also ends at a dynamic, at the next hairpin and with its section.
"""

from __future__ import annotations

from itertools import groupby
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .marks import MarkRow

DYNAMICS = ("ppp", "pp", "p", "mp", "mf", "f", "ff", "fff", "fp", "sfz")
ENDS = ("<", ">", "end", *DYNAMICS)


def _places(marks):
    """``(after, opens, dynamics)`` for each side of a chord that ends or
    starts a hairpin: its marks before it, then those trailing it.  A dynamic
    written with an opener is where that hairpin starts, not its end."""
    for after in (False, True):
        names = [m.name for m in marks if m.after == after]
        if any(n in ENDS for n in names):
            opens = next((n for n in reversed(names) if n in ("<", ">")), None)
            yield after, opens, [n for n in names if n in DYNAMICS]


def _ends_at_start(bar) -> bool:
    """Whether a hairpin running into ``bar`` stops at its bar line."""
    return bool(bar.items) and any(not after for after, *_ in
                                   _places(bar.items[0].marks))


def _timeline(blocks):
    """Every bar in reading order, with ``None`` where a section starts."""
    for block in blocks:
        if type(block).__name__ == "SectionTitle":
            yield None
        for bar in getattr(block, "bars", []):
            if bar.section_open:            # a ``<=`` float starts one too
                yield None
            yield bar


def _wedge(row: MarkRow, shape: str, x0: float, x1: float,
           continued: bool, continues: bool) -> None:
    if x1 - x0 < 8 * row.k:
        return
    half, y = 5 * row.k, row.bottom + 10 * row.k
    # half the opening at each end; a broken hairpin stays ajar at the break
    if shape == "<":
        left, right = (1 / 3 if continued else 0), (2 / 3 if continues else 1)
    else:
        left, right = (2 / 3 if continued else 1), (1 / 3 if continues else 0)
    for side in (-half, half):
        row.add("line", x0, y + side * left, lane="below", x2=x1,
                y2=y + side * right, line_width=1.2 * row.k)


def draw(row: MarkRow) -> None:
    # what runs into this row; ``continued`` unless it opened on the barline
    shape, continued = None, False
    bars = _timeline(row.layout.doc.blocks)
    for bar in bars:
        if bar is row.row_bars[0]:
            break
        if bar is None:
            shape = None
            continue
        continued = True
        for it in bar.items:
            for after, opens, _ in _places(it.marks):
                shape, continued = opens, not after
    if continued and _ends_at_start(row.row_bars[0]):
        shape = None                    # the row above drew it to its end

    gap = 4 * row.k
    start = row.left + gap
    for _, spots in groupby(row.spots, lambda s: (s.x, s.mark.after)):
        spots = list(spots)
        at = spots[0]
        for after, opens, dynamics in _places([s.mark for s in spots]):
            x = at.x if not after else at.end if dynamics else at.x1
            if shape:
                _wedge(row, shape, start, x - gap, continued, False)
            shape, continued = opens, False
            start = x + sum(row.layout._text_width(
                n, "section_bold", 14 * row.k) + gap for n in dynamics)
    if not shape:
        return
    for bar in bars:                    # up to the last bar of this row
        if bar is row.row_bars[-1]:
            break
    after_row = next(bars, None)
    _wedge(row, shape, start, row.right - gap, continued,
           after_row is not None and not _ends_at_start(after_row))
