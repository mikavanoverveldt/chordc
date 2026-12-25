"""``!rhythm"8 8 4 r4 4"``: the hits of one bar as slash notation (SPEC 1.1).

Values are ``1 2 4 8 16``, ``r`` makes a rest, ``.`` dots, ``~`` ties.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING, Callable

from . import symbols

if TYPE_CHECKING:
    from .marks import MarkRow

_VALUE = re.compile(r"(r?)(16|1|2|4|8)(\.?)", re.I)
_FLAG = "M 0 0 C 5 30 75 45 45 100 C 60 62 30 48 0 42 Z"
#: the rests of the chord lines and their size there (chord size 34)
_RESTS = {1: (symbols.WHOLE_REST, 17.5, 5.24), 2: (symbols.HALF_REST, 17.5, 5.3),
          4: (symbols.QUARTER_REST, 9.15, 25.57),
          8: (symbols.EIGHTH_REST, 8.4, 14.48),
          16: (symbols.SIXTEENTH_REST, 10.88, 23.12)}


@dataclass
class Hit:
    value: int
    dot: bool = False
    rest: bool = False
    tie: bool = False               # tied to the next one

    @property
    def length(self) -> Fraction:
        """In whole notes."""
        return Fraction(3 if self.dot else 2, 2 * self.value)


def parse(text: str) -> tuple[list[Hit], bool, list[str]]:
    """``(hits, tied_in, problems)``; ``tied_in``: a leading ``~``."""
    hits: list[Hit] = []
    bad: list[str] = []
    tied_in = False
    for tok in re.findall(r"~|[^\s~]+", text):
        if tok == "~":
            if hits:
                hits[-1].tie = True
            else:
                tied_in = True
        elif m := _VALUE.fullmatch(tok):
            hits.append(Hit(int(m[2]), bool(m[3]), bool(m[1])))
        else:
            bad.append(f"unknown value '{tok}'")
    if tied_in and hits and hits[0].rest:
        tied_in = False
        bad.append("a rest cannot be tied")
    for i, hit in enumerate(hits):
        if hit.tie and (hit.rest or any(h.rest for h in hits[i + 1:i + 2])):
            hit.tie = False
            bad.append("a rest cannot be tied")
    return hits, tied_in, bad


def meter(signature) -> tuple[int, int]:
    """``"6:8"`` or ``"6/8"`` -> ``(6, 8)``; anything unreadable is 4/4."""
    m = re.match(r"\s*(\d+)\s*[/:]\s*(\d+)", str(signature or ""))
    if m and int(m[1]) and int(m[2]):
        return int(m[1]), int(m[2])
    return (2, 2) if str(signature).strip() in ("C|", "\u00a2") else (4, 4)


def check(doc, warn: Callable) -> None:
    """Warn about bars their rhythm does not fill, and give every ``!rhythm``
    mark the time signature in force (``mark.meter``), for the beams, and
    whether the bar before ties into it (``mark.tied``)."""
    sig = meter(doc.time_signature)
    told: set = set()               # ``%n`` copies would repeat a warning
    tied = False                    # does the bar before end in ``~``?
    for block in doc.blocks:
        for bar in getattr(block, "bars", []):
            if bar.timesig:
                sig = meter(bar.timesig)
            marks = [m for it in bar.items for m in it.marks
                     if m.name == "rhythm"]
            if not marks:
                tied = False
                continue
            marks[0].tied = tied
            hits: list[Hit] = []
            problems: list = []
            for mark in marks:
                mark.meter = sig
                found, _tied, bad = parse(mark.arg)
                hits += found
                problems += [(mark, text) for text in bad]
            if tied and hits and hits[0].rest:
                problems.append((marks[0], "a rest cannot be tied"))
            tied = bool(hits) and hits[-1].tie
            total = sum((h.length for h in hits), Fraction(0))
            # a lone whole rest is a silent bar in any time signature
            silent = [(h.value, h.dot, h.rest) for h in hits] == [
                (1, False, True)]
            if not problems and not silent and total != Fraction(*sig):
                problems = [(marks[-1], (
                    f"fills {float(total * sig[1]):g} of {sig[0]} beats "
                    f"in {sig[0]}/{sig[1]}"))]
            for mark, text in problems:
                key = (mark.line, mark.col, text)
                if key not in told:
                    told.add(key)
                    warn(f"!rhythm {text}", mark.line, mark.col,
                         end_col=mark.col + len(mark.arg) + 9, code="rhythm")


def draw(row: "MarkRow") -> None:
    """The rhythm of every bar of the row, under its chords."""
    bars: dict = {}                 # split bars may give it chord by chord
    for spot in row.spots:
        if spot.mark.name == "rhythm":
            bars.setdefault((spot.x0, spot.x1), []).append(spot.mark)
    k = row.k
    top = row.bottom + 3.0 * k      # the beams
    head_y = top + 14.0 * k         # top of the noteheads
    tie_y = head_y + 8.5 * k
    open_tie = None                 # ``(x, x1)``: from a head, in a bar
    for (x0, x1), marks in bars.items():
        hits, tied_in, _bad = parse(" ".join(m.arg for m in marks))
        if not hits:
            continue
        num, den = getattr(marks[0], "meter", (4, 4))
        total = max(Fraction(num, den), sum(h.length for h in hits))
        pad = 4.0 * k
        room = x1 - x0 - 2 * pad
        starts, t = [], Fraction(0)
        for h in hits:
            starts.append(t)
            t += h.length
        groups = _groups(hits, starts, (num, den))
        flagged = {g[0] for g in groups if len(g) == 1}
        needs = [((13.0 if i in flagged else
                   10.0 if h.rest or h.value < 4 else 9.5)
                  + (4.0 if h.dot else 0.0)) * k for i, h in enumerate(hits)]
        # narrow notes only when the bar cannot hold them all side by side
        squeeze = min(1.0, room / sum(needs))
        u = k * squeeze             # widths
        v = k * max(0.7, squeeze)   # heights of heads and rests
        head = 8.0 * u
        # whole and half notes are diamonds, a bit bigger to stand out
        widths = [{1: 12.0, 2: 10.0}.get(h.value, 8.0) * u for h in hits]
        xs = [x0 + pad + at for at in _space(
            [h.length for h in hits], [n * squeeze for n in needs], room,
            total)]
        if len(hits) == 1 and hits[0].rest and hits[0].value == 1:
            xs = [(x0 + x1) / 2.0 - 6.0 * k]

        # ties: into this bar first, so that one arrival is drawn once
        mids = [x + w / 2.0 for x, w in zip(xs, widths)]
        first_x = mids[0]
        if open_tie and abs(open_tie[1] - x0) < 0.5 and not hits[0].rest:
            _tie(row, open_tie[0], first_x, tie_y)
        else:
            if open_tie:
                _tie(row, open_tie[0], open_tie[1] + 4.0 * k, tie_y)
            # ``marks[0].tied``: from the row above, without its own ``~``
            if (tied_in or getattr(marks[0], "tied", False)) \
                    and not hits[0].rest:
                _tie(row, x0 - 4.0 * k, first_x, tie_y)
        open_tie = None
        for i, h in enumerate(hits):
            if not h.tie:
                continue
            if i + 1 < len(hits):
                _tie(row, mids[i], mids[i + 1], tie_y)
            else:
                open_tie = (mids[i], x1)

        for h, x, width in zip(hits, xs, widths):
            if h.rest:
                shape, w, height = _RESTS[h.value]
                w, height = w * 0.72 * squeeze * k, height * 0.72 * v
                _fill(row, symbols.outline(shape), x, top + 11.0 * k
                      - height / 2.0, w, height, "rest")
                dot_x = x + w + 2.0 * u
            else:
                _head(row, h.value, x, head_y, width, v)
                dot_x = x + width + 2.2 * u
                if h.value > 1:
                    # from a slash's upper end, or a diamond's right point
                    end = head_y + (4.0 * v if h.value == 2 else 0.5 * v)
                    _rect(row, x + width - 1.0 * k, top, 1.0 * k, end - top,
                          "stem")
            if h.dot:
                row.add("circle", dot_x, head_y + 4.0 * v, lane="below",
                        width=1.3 * v, height=1.3 * v, fill=True,
                        line_width=0, meta={"rhythm": "dot"})
        _beams(row, hits, groups, [x + head - 1.0 * k for x in xs], top, u)
    if open_tie:
        _tie(row, open_tie[0], open_tie[1] + 4.0 * k, tie_y)


def _space(lengths: list, needs: list, room: float,
           total: Fraction) -> list[float]:
    """Where each note starts: in proportion to time, except that none gets
    less room than it needs."""
    tight: set = set()
    while True:
        free = room - sum(needs[i] for i in tight)
        time = total - sum(lengths[i] for i in tight)
        more = {i for i, n in enumerate(needs) if i not in tight
                and free * float(lengths[i] / time) < n}
        if not more:
            break
        tight |= more
    xs, x = [], 0.0
    for i, length in enumerate(lengths):
        xs.append(x)
        x += needs[i] if i in tight else free * float(length / time)
    return xs


def _head(row, value: int, x: float, y: float, w: float, v: float) -> None:
    """A slash for quarters and shorter, a hollow diamond for long values."""
    h = 8.0 * v
    if value >= 4:
        shape = [[(x, y + h), (x + w * 0.55, y + h), (x + w, y),
                  (x + w * 0.45, y)]]
    else:
        shape = symbols.fit(symbols.outline(symbols.DIAMOND), x, y - v,
                            w, 10.0 * v)
    row.add("path", x, y, lane="below", points=shape, fill=True,
            meta={"rhythm": "head"})


def _groups(hits: list, starts: list, signature: tuple) -> list[list[int]]:
    """The eighths and sixteenths, by the beat they share; one alone gets a
    flag."""
    num, den = signature
    # compound time (6/8, 12/8) counts in dotted beats
    beat = Fraction(3, den) if den >= 8 and num % 3 == 0 else Fraction(1, 4)
    groups: list[list[int]] = []
    last = None
    for i, (h, start) in enumerate(zip(hits, starts)):
        key = start // beat
        if h.rest or h.value < 8 or (start + h.length) > (key + 1) * beat:
            key = None              # no beam over rests or the beat
            if h.value >= 8 and not h.rest:
                groups.append([i])
        elif key == last:
            groups[-1].append(i)
        else:
            groups.append([i])
        last = key
    return groups


def _beams(row, hits: list, groups: list, stems: list, top: float,
           u: float) -> None:
    """A flag, or one beam over the group."""
    k = row.k
    for group in groups:
        if len(group) == 1:
            i = group[0]
            for level in range(1 if hits[i].value == 8 else 2):
                _fill(row, symbols.outline(_FLAG), stems[i] + 0.9 * k,
                      top + level * 4.2 * k, 4.5 * u, 9.0 * k, "flag")
            continue
        _rect(row, stems[group[0]], top, stems[group[-1]] - stems[group[0]]
              + 1.0 * k, 2.6 * k, "beam")
        for n, i in enumerate(group):
            if hits[i].value != 16:
                continue
            if n and hits[group[n - 1]].value == 16:
                continue            # joined from the one before
            end = n
            while end + 1 < len(group) and hits[group[end + 1]].value == 16:
                end += 1
            a, b = stems[i], stems[group[end]] + 1.0 * k
            if end == n:            # alone: a stub towards its neighbour
                a, b = (a, a + 5.0 * u) if n == 0 else (b - 5.0 * u, b)
            _rect(row, a, top + 4.2 * k, b - a, 2.2 * k, "beam")


def _rect(row, x: float, y: float, w: float, h: float, what: str) -> None:
    row.add("rect", x, y, lane="below", width=w, height=h, fill=True,
            line_width=0, meta={"rhythm": what})


def _fill(row, shape: list, x: float, y: float, w: float, h: float,
          what: str) -> None:
    row.add("path", x, y, lane="below", fill=True,
            points=symbols.fit(shape, x, y, w, h), meta={"rhythm": what})


def _tie(row, x: float, end: float, y: float) -> None:
    """A tie under the noteheads: the chart's tie sign, turned over."""
    shape = [[(px, -py) for px, py in c]
             for c in symbols.outline(symbols.TIE)]
    _fill(row, shape, x, y, end - x, 4.0 * row.k, "tie")
