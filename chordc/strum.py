"""``STRUM D - D U - U D U``: stroke arrows with the beat counted beneath.

One token is one eighth note; the count restarts on every bar of the meter.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_LINE_RE = re.compile(r"^STRUM(?=\s)")
_STROKE_RE = re.compile(r">?[DUX-]|[DUX-]>", re.I)


@dataclass
class Strum:
    #: ``(stroke, accent)``; stroke is ``D``, ``U``, ``x`` (mute) or ``-``
    strokes: list = field(default_factory=list)
    line: int = 0


def scan(line: str) -> list:
    """``(start, word, valid)`` for each token after ``STRUM`` in a stripped
    line, up to a ``#`` comment.  Empty when this is not a strum line (no
    ``STRUM``, or fewer than half the tokens are strokes: prose)."""
    if not _LINE_RE.match(line):
        return []
    out = []
    for m in re.finditer(r"\S+", line[5:]):
        if m[0].startswith("#"):
            break
        out.append((m.start() + 5, m[0], bool(_STROKE_RE.fullmatch(m[0]))))
    good = sum(ok for _start, _word, ok in out)
    return out if good and 2 * good >= len(out) else []


def stroke(word: str) -> tuple[str, bool]:
    s = word.strip(">").upper()
    return ("x" if s == "X" else s), ">" in word


def counting(meter: str) -> tuple[int, bool]:
    """``(eighths per bar, count "1 & 2 &")``; 3:8, 6:8 ... count each eighth."""
    m = re.fullmatch(r"\s*(\d+)\s*[:/]\s*(\d+)\s*", meter or "")
    num, den = (int(m[1]), int(m[2])) if m else (4, 4)
    if not 1 <= num <= 16 or den not in (2, 4, 8):
        num, den = 4, 4
    return (num, False) if den == 8 else (num * 8 // den, True)


def meter_after(blocks: list, current: str) -> str:
    """The meter of the row under a pattern: a change written on that row
    already counts.  ``blocks`` are the ones after the pattern."""
    from .parser import ChordRow, SectionTitle

    for b in blocks:
        if isinstance(b, SectionTitle):
            break
        if isinstance(b, ChordRow) and b.bars:
            return b.bars[0].timesig or current
    return current


def height(k: float, strum: Strum, meter: str) -> float:
    per_line = _per_line(counting(meter)[0])
    lines = -(-len(strum.strokes) // per_line)
    return lines * _line_height(k, strum)


def _per_line(per_bar: int) -> int:
    return per_bar * max(1, 32 // per_bar)      # whole bars only


def _line_height(k: float, strum: Strum) -> float:
    return (54.0 if any(a for _s, a in strum.strokes) else 45.0) * k


def draw(lay, strum: Strum, meter: str) -> None:
    """Draw ``strum`` at the layout's cursor and advance it."""
    from .layout import Prim

    k, col = lay.k, lay.s.font_color
    per_bar, ands = counting(meter)
    per_line = _per_line(per_bar)
    pitch = min(26.0 * k, lay.staff_width / min(per_line, len(strum.strokes)))
    head = min(4.6 * k, pitch * 0.4)
    stem = head * 0.32
    size = min(12.0 * k, pitch * 0.65)
    row_h = _line_height(k, strum)
    lift = row_h - 45.0 * k                     # room for the accents

    for first in range(0, len(strum.strokes), per_line):
        lay._break_before(row_h)
        lay._page_has_content = True
        prims = lay._cur.prims
        top = lay._y + 6.0 * k + lift
        bottom = top + 20.0 * k
        meta = {"line": strum.line}

        def rule(x0, y0, x1, y1, width, role):
            prims.append(Prim("line", x0, y0, x2=x1, y2=y1, color=col,
                              line_width=width * k,
                              meta={**meta, "role": role}))

        for i, (s, accent) in enumerate(strum.strokes[first:first + per_line]):
            left = lay.staff_left + i * pitch
            cx = left + pitch / 2.0
            beat = i % per_bar
            if i and not beat:
                rule(left, top, left, bottom + 15.0 * k, 0.5, "strum_bar")
            if s in ("D", "U"):
                tail, tip = (top, bottom) if s == "D" else (bottom, top)
                neck = tip + (-8.0 if s == "D" else 8.0) * k
                lay._path([[(cx - stem, tail), (cx + stem, tail),
                            (cx + stem, neck), (cx + head, neck), (cx, tip),
                            (cx - head, neck), (cx - stem, neck)]], col,
                          {**meta, "role": "strum_down" if s == "D"
                           else "strum_up"})
            elif s == "x":
                mid = (top + bottom) / 2.0
                for dy in (head, -head):
                    rule(cx - head, mid - dy, cx + head, mid + dy, 1.8,
                         "strum_mute")
            else:
                mid = (top + bottom) / 2.0
                rule(cx - head * 0.7, mid, cx + head * 0.7, mid, 0.9,
                     "strum_miss")
            if accent:
                for y in (top - 8.0 * k, top - 2.0 * k):
                    rule(cx - head, y, cx + head, top - 5.0 * k, 1.1,
                         "strum_accent")
            count = ("&" if beat % 2 else str(beat // 2 + 1)) if ands \
                else str(beat + 1)
            prims.append(Prim(
                "text", cx, bottom + 13.0 * k, text=count, font="body",
                size=size, color=col, align="center",
                meta={**meta, "role": "strum_count"}))
        lay._y += row_h
