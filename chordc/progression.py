"""Find a chord progression in a chart, in any key (library ``chords:`` search).

Only the distances between the roots and each chord's family count, so chord
names and Nashville numbers ask the same question.  A match stays inside one
section, with ``%`` and repeats played out.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import NamedTuple, Optional

from .chord import MAJOR, MINOR, POWER, SUS, Chord, note_to_pc, parse_chord
from .inline_lyrics import LyricLine
from .parser import ChordRow, SectionTitle, parse

_NUMBER_RE = re.compile(
    r"^([#b\u266f\u266d]*)([1-7])(.*?)(?:/([#b\u266f\u266d]*)([1-7]))?$")
#: no third: such a chord in a chart stands for major or minor
_OPEN = (SUS, POWER)
_EXAMPLE = "for example chords: F G Em Am or chords: 4 5 3m 6m"


class _Change(NamedTuple):
    root: int
    kind: str
    bass: Optional[int]


def _change(chord: Chord) -> _Change:
    return _Change(note_to_pc(chord.root), chord.quality,
                   note_to_pc(chord.bass) if chord.bass else None)


def _degree(accidentals: str, number: str) -> int:
    return note_to_pc("CDEFGAB"[int(number) - 1] + accidentals)


def _same_harmony(a: _Change, b: _Change) -> bool:
    return (a.root == b.root
            and (a.kind == b.kind or a.kind in _OPEN or b.kind in _OPEN))


def _collapse(changes, with_bass: bool) -> list[_Change]:
    """One entry per change of harmony: ``C C7 Csus4`` is a single C."""
    out: list[_Change] = []
    for change in changes:
        if not with_bass:
            change = change._replace(bass=None)
        last = out[-1] if out else None
        if (last and last.bass == change.bass
                and _same_harmony(last, change)):
            if last.kind in _OPEN:
                out[-1] = change
            continue
        out.append(change)
    return out


def read_query(text: str, german: bool = False) -> list[_Change]:
    """The changes typed after ``chords:``; ``ValueError`` says what is wrong."""
    text = text.strip()
    separators = r"\s,|>\u2013\u2014\u2192"
    if not re.search(f"[{separators}]", text):
        separators += "-"               # ``1-5-6-4``; else ``6-`` is minor
    words = [w for w in re.split(f"[{separators}]+", text) if w.strip("-")]
    # ``b7`` is a flat seven among numbers and a B7 among chord names
    numbers = (any(w[0] in "1234567" for w in words)
               or all(_NUMBER_RE.match(w) for w in words))
    # typed without Shift, a small letter does not mean minor
    unshifted = text == text.lower()
    wanted: list[_Change] = []
    for word in words:
        if numbers:
            number = _NUMBER_RE.match(word)
            chord = number and parse_chord("C" + number[3])
            if not chord or chord.root != "C":
                raise ValueError(f"\u201c{word}\u201d is not a chord number.")
            wanted.append(_Change(
                _degree(number[1], number[2]), chord.quality,
                _degree(number[4], number[5]) if number[5] else None))
        else:
            chord = parse_chord(
                word[:1].upper() + word[1:] if unshifted else word, german)
            if not chord or not chord.root:
                raise ValueError(f"\u201c{word}\u201d is not a chord.")
            wanted.append(_change(chord))
    wanted = _collapse(wanted, any(c.bass is not None for c in wanted))
    if len(wanted) < 2:
        raise ValueError(f"Type at least two different chords, {_EXAMPLE}.")
    return wanted


@lru_cache(maxsize=4096)
def _sections(source: str, german: bool) -> list[tuple[str, list[_Change]]]:
    """``(section name, chords as played)``; "" before the first title.

    Chords over words (``~`` lines) count only in a section without bars:
    beside a chord grid they repeat it.
    """
    sections: list[tuple[str, list]] = [("", [])]       # (name, bars)
    sung: dict[int, list] = {}          # section index -> chords over words
    start = volta = 0
    for block in parse(source, german=german).blocks:
        if isinstance(block, SectionTitle):
            sections.append((block.text, []))
            start, volta = 0, None
        if isinstance(block, LyricLine):
            sung.setdefault(len(sections) - 1, []).extend(
                _change(c) for c in block.chords if c.root)
        if not isinstance(block, ChordRow):
            continue
        for label, boxed in ((block.float_left, block.float_left_boxed),
                             (block.float_right, block.float_right_boxed)):
            if label and boxed:         # ``<= Chorus`` is a title too
                sections.append((label, []))
                start, volta = 0, None
        bars = sections[-1][1]
        for bar in block.bars:
            if bar.repeat_open:
                start, volta = len(bars), None
            if bar.volta and not volta:
                volta = len(bars)
            simile = next((i.simile for i in bar.items if i.simile), 0)
            if simile:
                played = [b for b in bars if b][-simile:]
                bars.append([c for earlier in played for c in earlier])
            else:
                bars.append([_change(i.chord) for i in bar.items
                             if i.chord and i.chord.root])
            if bar.repeat_close:        # second time round, up to the ending
                bars.extend(bars[start:volta or None])
    return [(name, [c for bar in bars for c in bar] or sung.get(k, []))
            for k, (name, bars) in enumerate(sections)]


def _fits(w: _Change, p: _Change, shift: int) -> bool:
    return ((p.root - w.root - shift) % 12 == 0
            and (p.kind == w.kind
                 or (p.kind in _OPEN and w.kind in (MAJOR, MINOR)))
            and (w.bass is None
                 or (p.bass is not None
                     and (p.bass - w.bass - shift) % 12 == 0)))


def _matches(wanted: list[_Change], played: list[_Change], at: int) -> bool:
    """Whether ``wanted`` is played from ``played[at]`` on."""
    shift = played[at].root - wanted[0].root
    for n, w in enumerate(wanted):
        # no bass typed: whatever the bass does under that chord is still it
        if n and wanted[n - 1].bass is None:
            held = played[at - 1]
            while (at < len(played) and not _fits(w, played[at], shift)
                   and _same_harmony(held, played[at])):
                at += 1
        if at >= len(played) or not _fits(w, played[at], shift):
            return False
        at += 1
    return True


def find(source: str, wanted: list[_Change],
         german: bool = False) -> Optional[list[str]]:
    """Names of the sections playing ``wanted``; ``None`` if none does."""
    with_bass = any(w.bass is not None for w in wanted)
    found: Optional[list[str]] = None
    for name, changes in _sections(source, german):
        played = _collapse(changes, with_bass)
        if any(_matches(wanted, played, i) for i in range(len(played))):
            found = found or []
            if name and name not in found:
                found.append(name)
    return found
