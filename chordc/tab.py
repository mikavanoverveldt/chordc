"""Pasted ASCII tab (``e|--0--3--|``): detection and drawing (SPEC 1.1).

Character columns are kept, so the notes line up as they were typed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_LINE_RE = re.compile(
    r"^\s*(?P<name>[A-Ha-h][#b\u266f\u266d]?)?\s*:?"
    r"(?P<body>\|[-0-9a-ehoprstvxPSTX/\\^~().*=<>|:\[\]]*?)"
    # words only count after a closing ``|``, or ``|--  Am --|`` is eaten
    r"(?:(?:(?<=\|)\s*|\s+)(?P<count>\(?(?:x\s*\d+|\d+\s*x)\)?)"
    r"|(?<=\|)\s+(?P<note>\S.*?))?"
    r"\s*$")
_COMMENT_RE = re.compile(r"\s#.*")
#: longer lines continue on a further staff; more columns are unreadable
MAX_COLS = 120


@dataclass
class TabStaff:
    names: list = field(default_factory=list)     # string names, "" if none
    strings: list = field(default_factory=list)   # each starts at its ``|``
    note: str = ""                                # ``x2`` and the like
    line: int = 0


def _match(line: str):
    m = _LINE_RE.match(_COMMENT_RE.sub("", line))
    return m if m and m["body"].count("-") >= 2 else None


def find_tabs(lines: list) -> dict:
    """``{first line index: 6 or 4}`` for every tab system in ``lines``.

    Only a run of exactly that many lines counts, or of several systems
    written without a blank line between them (the string names repeat).
    """
    found: dict = {}
    names: list = []
    for i, line in enumerate(list(lines) + [""]):
        m = _match(line)
        if m:
            names.append((m["name"] or "").lower())
            continue
        for size in (6, 4):
            if names and len(names) % size == 0 \
                    and names == names[:size] * (len(names) // size):
                found.update((k, size)
                             for k in range(i - len(names), i, size))
                break
        names = []
    return found


def _bar_columns(strings: list) -> list:
    """Columns where at least half of the strings have a ``|``."""
    width = max(map(len, strings))
    return [c for c in range(width)
            if 2 * sum(s[c:c + 1] == "|" for s in strings) >= len(strings)]


def parse_tab(lines: list, lineno: int) -> list:
    """The staves for one system; a long one is cut after a bar line."""
    matches = [_match(line) for line in lines]
    names = [m["name"] or "" for m in matches]
    strings = [m["body"] for m in matches]
    note = "  ".join(dict.fromkeys(
        m["count"] or m["note"] for m in matches if m["count"] or m["note"]))
    staves = []
    while max(map(len, strings)) > MAX_COLS:
        cuts = [c + 1 for c in _bar_columns(strings) if 0 < c < MAX_COLS]
        cut = cuts[-1] if cuts else MAX_COLS
        # without a bar line, at least never cut through a fret number
        while cut > 1 and any(s[cut - 1:cut + 1].isdigit()
                              and len(s) > cut for s in strings):
            cut -= 1
        staves.append(TabStaff(names, [s[:cut] for s in strings], "", lineno))
        strings = ["|" + s[cut:] for s in strings]
    staves.append(TabStaff(names, strings, note, lineno))
    return staves


def _top_pad(lay) -> float:
    # the top string's numbers stick out above it: clear a title box or text
    under = 4.0 if lay._above in ("title", "text") else 0.0
    return lay.m["tab_pad"] + 1.0 + under * lay.k


def tab_staff_height(lay, staff: TabStaff) -> float:
    return (_top_pad(lay) + (len(staff.strings) - 1) * 9.0 * lay.k
            + lay.m["tab_after"] - lay.m["tab_pad"])


def draw_tab_staff(lay, b: TabStaff) -> None:
    from .layout import Prim

    k, color = lay.k, lay.s.font_color
    pitch, size = 9.0 * k, 9.5 * k
    top = lay._y + _top_pad(lay)
    bottom = top + (len(b.strings) - 1) * pitch
    name_w = max(lay._text_width(n, "body", size) for n in b.names)
    x0 = lay.staff_left + (name_w + 4.0 * k if name_w else 0.0)
    room = lay.staff_left + lay.staff_width - x0
    note_size = size
    if b.note:
        note_size = min(size, size * 0.3 * room
                        / lay._text_width(b.note, "body", size))
        room -= lay._text_width(b.note, "body", note_size) + 6.0 * k
    cols = max(2, max(map(len, b.strings)))
    cw = min(8.5 * k, room / (cols - 1))
    size = min(size, cw * 1.8)
    end = x0 + (cols - 1) * cw

    def add(kind, x, y, role, line, **kw):
        lay._cur.prims.append(Prim(kind, x, y, color=color,
                                   meta={"role": role, "line": line}, **kw))

    def text(x, y, value, role, line, size, align="left"):
        add("text", x, y + size * 0.33, role, line, text=value, font="body",
            size=size, align=align)

    lay._page_has_content = True
    for i, (name, string) in enumerate(zip(b.names, b.strings)):
        y, line = top + i * pitch, b.line + i
        if name:
            text(lay.staff_left, y, name, "tab_name", line, size)
        at = x0
        # a fret number is one word, every other sign keeps its own column
        for m in re.finditer(r"\d+|[^-=|\d]", string):
            mid = x0 + (m.start() + m.end() - 1) / 2.0 * cw
            half = lay._text_width(m.group(), "body", size) / 2.0 + 0.6
            if mid - half > at:
                add("line", at, y, "tab_line", line, x2=mid - half, y2=y,
                    line_width=0.3)
            at = max(at, mid + half)
            text(mid, y, m.group(), "tab_fret", line, size, "center")
        if end > at:
            add("line", at, y, "tab_line", line, x2=end, y2=y,
                line_width=0.3)
    for c in _bar_columns(b.strings):
        add("line", x0 + c * cw, top, "tab_bar", b.line, x2=x0 + c * cw,
            y2=bottom, line_width=0.7)
    if b.note:
        text(end + 6.0 * k, (top + bottom) / 2.0, b.note, "tab_note", b.line,
             note_size)
