"""Rehearsal letters: A, B, C ... for the section titles of one chart."""

from __future__ import annotations

from .inline_lyrics import LyricLine
from .parser import ChordRow, SectionTitle


def _chords(bar) -> tuple:
    """What a bar plays; pushes, colours and annotations don't count."""
    out = []
    for it in bar.items:
        c = it.chord
        if c is not None:
            out.append((c.root, c.suffix, c.bass, c.blank, c.nc))
        elif it.rest or it.simile or it.slash:
            out.append((it.rest, it.simile, it.slash))
    return tuple(out)


def rehearsal_letters(blocks: list) -> dict:
    """``{id(title block): letter}`` for every non-empty section title.

    The same title over the same bars reuses its letter, however the lines
    are broken; a title with no chords under it ("play the chorus again")
    takes the letter that title had last.
    """
    sections: list = []              # (title block, its bars, chords sung)
    bars = None
    for b in blocks:
        if isinstance(b, SectionTitle):
            bars, sung = [], []
            sections.append((b, bars, sung))
        elif isinstance(b, LyricLine) and bars is not None:
            sung.extend((c.root, c.suffix, c.bass) for c in b.chords)
        elif isinstance(b, ChordRow) and bars is not None:
            if b.delimiter:          # ``<=`` / ``>=`` starts its own section
                bars = None
            else:
                bars.extend(_chords(bar) for bar in b.bars)

    out: dict = {}
    seen: dict = {}                  # (title, bars) -> letter
    latest: dict = {}                # title -> letter
    used = 0
    for block, bars, sung in sections:
        bars = bars or sung          # beside bars, ``~`` lines are just words
        title = " ".join(block.text.split()).casefold()
        if not title:
            continue
        key = (title, tuple(bars))
        letter = seen.get(key) if bars else latest.get(title)
        if letter is None:
            # A..Z, then AA, BB ...
            letter = chr(ord("A") + used % 26) * (used // 26 + 1)
            used += 1
            seen[key] = letter
        out[id(block)] = latest[title] = letter
    return out
