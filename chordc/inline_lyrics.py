"""``~`` lines: each ``[chord]`` printed above the syllable it is sung on."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from .chord import Chord, parse_chord
from .spacing import BOTTOM_MARGIN, TEXT_BOTTOM_MARGIN

#: a bracketed mark inside a lyric; group 1 is what stands in it
CHORD_MARK_RE = re.compile(r"\[([^\[\]]*[^\[\]\s][^\[\]]*)\]")

#: chords over words are smaller than the chords of the bar grid
CHORD_SCALE = 0.6


@dataclass
class Mark:
    """One ``[...]``: a chord, or a note printed as written (``chord=None``)."""

    text: str
    chord: Optional[Chord] = None
    col_start: int = 0
    col_end: int = 0


@dataclass
class LyricLine:
    #: ``(mark or None, the words up to the next mark)``
    parts: list = field(default_factory=list)
    line: int = 0
    color: Optional[str] = None         # the lasting ``P1``..``P9`` colour
    key: Optional[str] = None           # ``[A]`` key line before this line

    @property
    def chords(self) -> list[Chord]:
        return [m.chord for m, _words in self.parts if m and m.chord]


def parse_line(body: str, line: int, col0: int, german: bool,
               warn) -> LyricLine:
    """Parse the text after ``~``; ``col0`` is the 0-based column of ``body``."""
    if body.startswith(" "):
        body, col0 = body[1:], col0 + 1
    parts: list = []
    mark, pos = None, 0
    for m in CHORD_MARK_RE.finditer(body):
        parts.append((mark, body[pos:m.start()]))
        inner, col = m.group(1).strip(), col0 + m.start() + 1
        mark = Mark(inner, None, col, col0 + m.end() + 1)
        if inner.startswith("*") and len(inner) > 1:
            mark.text = inner[1:]               # ``[*softly]``: a note
        else:
            mark.chord = parse_chord(inner, german)
            if mark.chord is None:
                warn(f"'{inner}' is not a chord; printed as written "
                     "([*text] for a note)", line, col)
        pos = m.end()
    parts.append((mark, body[pos:]))
    for _mark, text in parts:
        if re.search(r"\[(?!\s*\])", text):     # ``[]`` is just text
            warn("unclosed '[' bracket", line, col0 + body.rindex("[") + 1)
            break
    return LyricLine([(m, t) for m, t in parts if m or t], line)


def _mid_word(before: str, after: str) -> bool:
    """Whether a break between the two splits a word that needs a hyphen."""
    return bool(before and after and not before[-1].isspace()
                and not after[0].isspace() and before[-1] != "-"
                and after[0] != "-")


class _Setter:
    """Measures and arranges one lyric line for a :class:`~.layout.Layout`."""

    def __init__(self, lay, b: LyricLine) -> None:
        self.lay, self.b = lay, b
        self.size = lay.size["text"]
        self.chord_size = lay.size["chord"] * CHORD_SCALE
        self.avail = lay.text_right - lay.staff_left
        self.indent = self.size * 1.2           # wrapped continuation lines
        self.hyphen = self.width("-")
        self.gap = self.chord_size * 0.3
        self.looks: dict = {}                   # id(mark) -> how it is drawn

    def width(self, text: str) -> float:
        return self.lay._text_width(text, "body", self.size)

    def look(self, mark: Mark) -> tuple:
        """``(text, font, size, parts, width)`` of a chord or note."""
        if id(mark) not in self.looks:
            lay = self.lay
            if mark.chord is None:
                text, room = mark.text, self.avail - self.indent
                if lay._text_width(text, "section_italic", self.size) > room:
                    text = lay._truncate(text, "section_italic", self.size,
                                         room)
                look = (text, "section_italic", self.size, [],
                        lay._text_width(text, "section_italic", self.size))
            else:
                from .parser import Item
                item = Item(chord=mark.chord)
                parts = lay._item_parts(item, self.chord_size)
                look = (lay._item_text(item), "chord", self.chord_size, parts,
                        lay._parts_width(parts, self.chord_size))
            self.looks[id(mark)] = look
        return self.looks[id(mark)]

    # -- arranging ------------------------------------------------------
    def place(self, pieces: list) -> tuple:
        """One printed line: ``(runs, marks, hyphens, text_end, right)``.

        A chord starts where its syllable starts; one that would run into the
        chord before it pushes the syllable along, hyphenating a split word.
        """
        runs: list = []             # [x, text]
        marks: list = []            # (x, mark)
        hyphens: list = []
        pen = right = 0.0
        chord_end = None
        before = ""
        for mark, text in pieces:
            x = pen
            if mark is not None:
                if chord_end is not None:
                    x = max(pen, chord_end + self.gap)
                if x - pen > 1.0 and _mid_word(before, text):
                    x = max(x, pen + self.hyphen * 1.6)
                    hyphens.append((pen + x - self.hyphen) / 2.0)
                chord_end = x + self.look(mark)[4]
                marks.append((x, mark))
                right = max(right, chord_end)
            if not runs or x > pen + 0.01:
                runs.append([x, text])
            else:
                runs[-1][1] += text
            if text.strip():
                right = max(right, x + self.width(text.rstrip()))
            pen = x + self.width(text)
            before = text
        return runs, marks, hyphens, pen, right

    def pieces(self) -> list:
        """``(mark, syllable)`` pairs; a syllable keeps its trailing space."""
        out: list = []
        for mark, text in self.b.parts:
            for chunk in re.findall(r"^\s+|\S+\s*", text) or [""]:
                if self.width(chunk.rstrip()) > self.avail - self.indent:
                    cut = self.lay._break_word(
                        chunk, "body", self.size,
                        self.avail - self.indent - self.hyphen)
                else:
                    cut = [chunk]
                for piece in cut:
                    out.append((mark, piece))
                    mark = None
        return out

    def wrap(self) -> list[list]:
        """Break at spaces; inside a word only when the word fills a line."""
        words: list = []
        before = " "
        for mark, text in self.pieces():
            if words and before and not before[-1].isspace() \
                    and not text[:1].isspace():
                words[-1].append((mark, text))
            else:
                words.append([(mark, text)])
            before = text
        lines: list = [[]]

        def fits(more: list, spare: float = 0.0) -> bool:
            room = self.avail - (self.indent if len(lines) > 1 else 0.0)
            return self.place(lines[-1] + more)[4] <= room - spare

        def add(more: list) -> None:
            if not lines[-1] and len(lines) > 1:        # no leading space
                mark, text = more[0]
                more = [(mark, text.lstrip())] + more[1:]
                if mark is None and not more[0][1]:
                    more = more[1:]
            lines[-1].extend(more)

        for word in words:
            if not fits(word) and lines[-1]:
                lines.append([])
            if fits(word):
                add(word)
                continue
            for piece in word:
                if lines[-1] and not fits([piece], self.hyphen):
                    lines.append([])
                add([piece])
        return [line for line in lines if line]

    def lines(self) -> list[tuple]:
        """``(placed, chord_baseline, text_baseline, height)`` per printed
        line, the baselines measured down from the line's top."""
        out = []
        wrapped = self.wrap()
        for k, pieces in enumerate(wrapped):
            runs, marks, hyphens, pen, right = self.place(pieces)
            if k + 1 < len(wrapped) and _mid_word(pieces[-1][1],
                                                  wrapped[k + 1][0][1]):
                hyphens.append(pen)
            words = any(run[1].strip() for run in runs)
            chord_y = self.chord_size * 0.85 if marks else 0.0
            height = chord_y + self.chord_size * 0.25 if marks else 0.0
            text_y = height + self.size * 0.8
            if words or not marks:
                height = text_y + self.size * 0.5     # air between pairs
            out.append(((runs, marks, hyphens), chord_y, text_y, height))
        return out

    # -- drawing --------------------------------------------------------
    def draw(self, top: float, left: float, placed: tuple, chord_y: float,
             text_y: float) -> None:
        from .layout import Prim
        from .parser import Item
        lay, line = self.lay, self.b.line
        prims = lay._cur.prims

        def words(x: float, text: str) -> None:
            lead = len(text) - len(text.lstrip())
            if text.strip():
                prims.append(Prim(
                    "text", left + x + self.width(text[:lead]), top + text_y,
                    text=text.strip(), font="body", size=self.size,
                    color=lay.s.font_color, meta={"line": line}))

        runs, marks, hyphens = placed
        for x, mark in marks:
            text, font, size, parts, w = self.look(mark)
            if text.strip():
                item = Item(chord=mark.chord, color=self.b.color)
                prims.append(Prim(
                    "text", left + x, top + chord_y, text=text, font=font,
                    size=size, color=lay._chord_color(item), parts=parts,
                    meta={"role": "lyric_chord", "line": line,
                          "src": lay._span(line, mark.col_start,
                                           mark.col_end)}))
                if mark.chord:
                    lay.chord_spots.append(
                        (prims[-1], lay.chord_of(item), line, w))
        for x, text in runs:
            words(x, text)
        for x in hyphens:
            words(x, "-")


def height(lay, b: LyricLine) -> float:
    """Height of the whole (wrapped) line, for keeping titles with it."""
    return sum(line[3] for line in _Setter(lay, b).lines())


def draw(lay, b: LyricLine) -> None:
    if b.key:
        lay.key_pc = lay._row_key_pc(b.key)
    setter = _Setter(lay, b)
    lines = setter.lines()
    if not lines:
        return
    keep = TEXT_BOTTOM_MARGIN - BOTTOM_MARGIN
    lay._break_before(sum(line[3] for line in lines) + keep)
    # clear of whatever is above; lyric lines already stack without this
    pad = 0.0
    page, end = getattr(lay, "_lyric_end", (None, 0.0))
    if page is not lay._cur or end != lay._y:
        pad = {"title": 8.0, "text": 5.0, "row": 0.0}.get(lay._above, 4.0)
    lay._y += pad * lay.k
    start = len(lay._cur.prims)
    for k, (placed, chord_y, text_y, line_h) in enumerate(lines):
        if lay._break_before(line_h + keep):    # longer than a page
            start = len(lay._cur.prims)
        if not k and b.key:
            key = "[" + lay._transpose_text("[" + b.key + "]") + "]"
            key, size = lay._shrink(key, "body", lay.size["text"] + 2.0,
                                    max(1.0, lay.staff_left - 5.84), 0.5)
            lay._styled_text(3.84, lay._y + (chord_y or text_y), key, "body",
                             size, "", {"line": b.line})
        setter.draw(lay._y, lay.staff_left + (setter.indent if k else 0.0),
                    placed, chord_y, text_y)
        lay._page_has_content = True
        lay._y += line_h
    lay._above, lay._above_box = "text", 0.0
    lay._above_right = lay._text_edge(start)
    lay._lyric_end = (lay._cur, lay._y)
