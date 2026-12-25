"""Chord-line marks (``!name``, ``!name"arg"``; SPEC 1.1) and what draws them.

A feature writes ``draw(row: MarkRow)`` in its own file, which imports nothing
from the parser or layout, and adds ``"name": draw`` to :data:`DRAW`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable

#: ``!name``, ``!<``, ``!>``, ``!name"arg"``; ``!"arg"`` is the name ``text``
MARK_RE = re.compile(
    r'!(?:([<>]|[A-Za-z][A-Za-z0-9+.-]*)(?:"([^"]*)")?|"([^"]*)")')


@dataclass
class Mark:
    name: str
    arg: str = ""
    after: bool = False     # no chord follows on its line: it trails this one
    line: int = 0
    col: int = 0


@dataclass
class Spot:
    """A mark on the page: its chord from ``x`` to ``end``, in a bar from
    ``x0`` to ``x1`` (bar line to bar line)."""

    mark: Mark
    x: float
    end: float
    x0: float
    x1: float


@dataclass
class MarkRow:
    """One visual row, as a draw function sees it.

    A function is called once per row, from the first row holding one of its
    marks onwards.  It must keep no state (rows are drawn more than once):
    a span still open from an earlier row is found in ``before``.
    """

    #: ``add(kind, x, y, lane="above", **prim_fields)``; kinds are those of
    #: :class:`~chordc.layout.Prim`.  ``"above"`` ink ends above ``top`` and
    #: ``"below"`` ink starts under ``bottom``: both make room as needed.
    #: ``"on"`` stays where put, on the row.
    add: Callable
    spots: list             # every :class:`Spot` of this row, reading order
    before: list            # every :class:`Mark` of earlier rows
    later: list             # ... and of later rows: is an open span closed?
    bars: list              # ``(x0, x1)`` of each bar
    left: float
    right: float
    top: float              # top of the bar lines
    bottom: float           # just under the chords
    k: float                # font-size scale (M = 1)
    layout: Any             # for ``size``, ``s`` and ``_text_width``
    row_bars: list          # the parsed bar behind each entry of ``bars``


from .articulations import NAMES as ARTICULATIONS, draw as _articulations
from .bar_span import draw as _bar_span
from .cues import NAMES as _CUES, draw as _cues
from .dynamics import NAMES as _DYNAMICS, draw as _dynamics
from .hairpins import draw as _hairpins
from .rhythm import draw as _rhythm

#: mark name -> draw function; earlier functions sit nearer the bars
DRAW: dict[str, Callable[[MarkRow], None]] = {
    **dict.fromkeys(ARTICULATIONS, _articulations),
    "rhythm": _rhythm,              # nearest the bar, under it
    **dict.fromkeys(_DYNAMICS, _dynamics),
    "<": _hairpins, ">": _hairpins, "end": _hairpins,
    **dict.fromkeys(_CUES, _cues),
    "span": _bar_span, "endspan": _bar_span,
}
