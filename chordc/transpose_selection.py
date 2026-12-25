"""The editor's transpose command: a chart, or some of its lines, by semitones.

:mod:`chordc.transpose` does the rewriting; this adds the spelling a band would
read.  The result lands in a named key (G up one is Ab, not G#), and selected
lines are judged by their own chords, so a last chorus already moved up is
spelled from where it is now.
"""

from __future__ import annotations

import re
from typing import Optional

from .api import tokens
from .chord import MINOR, note_to_pc, parse_chord, pc_to_name
from .transpose import transpose_source

__all__ = ["transpose_lines"]

_KEY_LINE = re.compile(r"""^(\s*key\s*:\s*["']?)"""
                       r"([A-Ha-h][#b\u266f\u266d\u266e]{0,2})(.*)$", re.I)
_MINOR_KEY = re.compile(r"\s*(?:-|min|m(?![a-z]))")
#: semitones above the tonic of a major scale -> is that degree's triad minor?
_SCALE = {0: False, 2: True, 4: True, 5: False, 7: False, 9: True, 11: None}


def _key_name(pc: int, minor: bool, german: bool = False) -> str:
    """The usual name of a key: the one with the shorter key signature."""
    return pc_to_name(pc, pc % 12 in ((3, 10) if minor else (1, 3, 8, 10)),
                      german)


def _key_line(lines: list[str]):
    """``(index, match)`` of the front matter's ``key:`` line, or ``None``."""
    code = [i for i, line in enumerate(lines)
            if line.strip() and not line.lstrip().startswith("#")]
    if not code or lines[code[0]].strip() != "---":
        return None
    start = code[0]
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].strip() == "---"), start)
    for i in range(start + 1, end):
        match = _KEY_LINE.match(lines[i])
        if match:
            return i, match
    return None


def _fitting_key(chords: list[tuple[int, bool]], likely: list[int]) -> int:
    """The major key (pitch class) that explains ``chords`` best.

    ``likely`` wins a tie, earliest first.
    """
    def score(tonic: int) -> int:
        degrees = [((pc - tonic) % 12, minor) for pc, minor in chords]
        return sum(1 + (_SCALE[d] == minor) for d, minor in degrees
                   if d in _SCALE)

    return max([*likely, *range(12)], key=score)


def transpose_lines(source: str, semitones: int,
                    lines: Optional[list[int]] = None,
                    german: bool = False) -> str:
    """``source`` transposed, spelled for the 1-based ``lines`` (all if none).

    The whole text comes back, line for line; the caller keeps the lines it
    asked for.  A ``key:`` line is renamed to the new key.
    """
    found = _key_line(source.splitlines())
    home = None                         # relative major of the chart's key
    if found:
        index, match = found
        tonic = note_to_pc(match[2], german)
        minor = bool(_MINOR_KEY.match(match[3]))
        home = (tonic + 3 * minor) % 12

    if lines is None and home is not None:
        sounding = home
    else:
        chords = []
        for span in tokens(source)["spans"]:
            if span["type"] != "chord" or (lines and span["line"] not in lines):
                continue
            chord = parse_chord(span["text"])
            if chord and chord.root:
                chords.append((note_to_pc(chord.root, german),
                               chord.quality == MINOR))
        likely = [pc for pc, _ in chords[:1]]
        sounding = _fitting_key(chords,
                                likely if home is None else [home, *likely])

    out = transpose_source(source, semitones, german=german,
                           spell=_key_name(sounding + semitones, False, german))
    if found:
        new = out.splitlines(keepends=True)
        ending = new[index][len(new[index].rstrip("\r\n")):]
        name = _key_name(tonic + semitones, minor, german)
        new[index] = match[1] + name + match[3] + ending
        out = "".join(new)
    return out
