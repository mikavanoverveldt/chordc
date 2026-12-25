"""The words of a chart for the library search: lyric and annotation lines,
section titles, floating labels and chord annotations."""

from __future__ import annotations

import re

from .chord import parse_chord
from .parser import ChordRow, Document, SectionTitle, TextLine

_MARKER_RE = re.compile(r"\[([^\]\s]+)\]")


def _marker(match: re.Match) -> str:
    """``a[G]mazing`` is the word ``amazing``; ``key of [D]`` keeps its D."""
    if parse_chord(match[1], True) is None:
        return match[0]
    text = match.string
    inside_word = (text[max(match.start() - 1, 0):match.start()].isalpha()
                   or text[match.end():match.end() + 1].isalpha())
    return "" if inside_word else match[1]


def search_lines(doc: Document) -> list[str]:
    """Each distinct line once, in chart order."""
    found = [doc.kicker]
    for block in doc.blocks:
        if isinstance(block, (TextLine, SectionTitle)):
            found.append(" ".join(block.columns))
        elif isinstance(block, ChordRow):
            found += [block.float_left, block.float_right]
            found += [item.annotation
                      for bar in block.bars for item in bar.items]
    found.append(doc.lyrics.replace("*", ""))     # markdown emphasis
    lines = dict.fromkeys(
        " ".join(_MARKER_RE.sub(_marker, text).split())
        for text in found if text)
    return [line for line in lines if any(c.isalnum() for c in line)]
