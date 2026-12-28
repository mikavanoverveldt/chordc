"""MIDI backing track: chords, bass and a click, in the order the band plays.

A standard MIDI file written with the standard library.  Each chord is held for
its share of the bar and struck again on every ``,`` slash, blank cell or new
bar; ``N.C.`` and rests are silent.  Pitches are the written (concert) chords,
so a capo changes nothing.
"""

from __future__ import annotations

import re
import struct
from typing import Optional

from .chord import POWER, Chord, note_to_pc, transpose_note
from .compile import RenderOptions, key_offset
from .config import Settings
from .parser import ChordRow, Document, SectionTitle, parse
from .playorder import play_order

__all__ = ["export_midi"]

PPQ = 480                       # ticks per quarter note
DEFAULT_TEMPO = 120

_PIANO, _BASS, _DRUMS = 0, 1, 9     # channels; 9 is General MIDI percussion
_HIGH_BLOCK, _LOW_BLOCK = 76, 77
_PUSH = {1: PPQ // 2, 2: PPQ // 4}  # ``<`` an eighth early, ``<<`` a sixteenth

#: one part of a canonical chord suffix (``chord._parse_quality``)
_PART_RE = re.compile(
    r"maj|m7b5|dim7|dim|m|\+|sus2|sus4|sus|alt"
    r"|(?P<pre>add|/)?(?P<acc>[b#]?)(?P<num>13|11|9|7|6|5|4|2)")
#: semitones above the root of an added or altered degree
_DEGREE = {"2": 2, "4": 5, "5": 7, "6": 9, "7": 10, "9": 14, "11": 17,
           "13": 21}


def _intervals(chord: Chord) -> set[int]:
    """Semitones above the root; 12 and up are tensions."""
    third, fifth, seventh = 4, 7, None
    extra: set[int] = set()
    suffix = chord.suffix
    for m in _PART_RE.finditer(suffix):
        part, num = m[0], m["num"]
        if part == "m7b5":
            third, fifth, seventh = 3, 6, 10
        elif part in ("dim", "dim7"):
            third, fifth = 3, 6
            seventh = 9 if part == "dim7" else seventh
        elif part == "maj":
            seventh = 11
        elif part == "m":
            third = 3
        elif part == "+":
            fifth = 8
        elif part in ("sus2", "sus4", "sus"):
            if part != "sus" or third != 2:         # ``2sus`` stays sus2
                third = 2 if part == "sus2" else 5
        elif part == "alt":
            fifth, seventh = None, 10
            extra |= {13, 15, 20}
        else:
            shift = {"b": -1, "#": 1, "": 0}[m["acc"]]
            if m["pre"] == "add":
                extra.add(_DEGREE[num] + shift)
            elif num == "5":
                if shift:
                    fifth = 7 + shift
                elif chord.quality == POWER:
                    third = None
            elif num in ("2", "4"):
                third = _DEGREE[num]
            elif num == "7":
                seventh = seventh or 10
            else:
                extra.add(_DEGREE[num] + shift)
                # ``C9``/``C13`` carry their seventh; ``6/9``, ``m/9`` do not
                if not shift and num != "6" and not m["pre"] \
                        and "6" not in suffix:
                    seventh = seventh or 10
                    if num != "9":
                        extra.add(14)
                    if num == "11" and third == 4:
                        third = None        # the major third clashes
    if extra & {13, 15}:                # ``C13b9`` has one ninth
        extra.discard(14)
    return {0, third, fifth, seventh, *extra} - {None}


def _voicing(root: int, intervals: set[int]) -> tuple[int, ...]:
    """Close voicing around middle C, tensions in the octave above, so that
    chord changes move as little as possible."""
    notes = set()
    for i in intervals:
        low = 53 if i < 12 else 65
        notes.add(low + (root + i - low) % 12)
    return tuple(sorted(notes))


def _bass(pc: int) -> int:
    return 28 + (pc - 4) % 12           # from the low E of a bass guitar up


def _sound(chord: Optional[Chord], last: tuple, transpose: int) -> tuple:
    """``(chord notes, bass note or None)``; ``last`` for a slash or ``*``."""
    if chord is None:
        return last
    if chord.nc:
        return (), None

    def pc(name: str) -> int:
        return (note_to_pc(name) + transpose) % 12

    if chord.blank:                     # ``*/G``: only the bass moves
        return (last[0], _bass(pc(chord.bass))) if chord.bass else last
    return (_voicing(pc(chord.root), _intervals(chord)),
            _bass(pc(chord.bass or chord.root)))


def _rest_ticks(kind: str) -> float:
    return PPQ * 4 / int(kind[1:].rstrip(".")) * (1.5 if "." in kind else 1)


def _lengths(items: list, ticks: int, num: int) -> list[float]:
    """Ticks per item.  Rests last as written; the others share what is left
    in whole beats, the first ones longer (three chords in 4/4 are 2 + 1 + 1).
    """
    rests = [_rest_ticks(it.rest) if it.rest else None for it in items]
    others = rests.count(None)
    free = ticks - sum(r or 0 for r in rests)
    if others and free <= 0:            # the rests overfill the bar
        rests, others, free = [None] * len(items), len(items), ticks
    beats = free / (ticks / num)
    if others and beats >= others and abs(beats - round(beats)) < 1e-6:
        each, more = divmod(round(beats), others)
        shares = iter([(each + (k < more)) * ticks / num
                       for k in range(others)])
    else:
        shares = iter([free / max(1, others)] * others)
    return [next(shares) if r is None else r for r in rests]


def _vlq(value: int) -> bytes:
    out = [value & 0x7F]
    while value > 0x7F:
        value >>= 7
        out.append(0x80 | value & 0x7F)
    return bytes(reversed(out))


def _meta(kind: int, data: bytes) -> bytes:
    return bytes((0xFF, kind)) + _vlq(len(data)) + data


def _track(name: str, events: list, end: int) -> bytes:
    """An ``MTrk`` chunk from ``(tick, rank, message)``; a lower rank goes
    first at the same tick (meta, note off, note on)."""
    data = bytearray()
    now = 0
    events = [(0, 0, _meta(0x03, name.encode("utf-8")))] + events
    for tick, _, message in sorted(events, key=lambda e: e[:2]):
        data += _vlq(tick - now) + message
        now = tick
    data += _vlq(max(0, end - now)) + _meta(0x2F, b"")
    return b"MTrk" + struct.pack(">I", len(data)) + bytes(data)


def _notes(channel: int, pitches, velocity: int, start: int, end: int) -> list:
    return [event for p in pitches for event in (
        (start, 2, bytes((0x90 | channel, p, velocity))),
        (end, 1, bytes((0x80 | channel, p, 0))))]


def _section_starts(doc: Document) -> set[int]:
    """``id`` of the first bar of each section."""
    starts: set[int] = set()
    opened = False
    for block in doc.blocks:
        if isinstance(block, SectionTitle):
            opened = True
        elif isinstance(block, ChordRow) and block.bars:
            if opened or block.delimiter:
                starts.add(id(block.bars[0]))
            opened = False
    return starts


def _marker(title: str, transpose: int, german: bool) -> str:
    """A section title without the ``[D]`` brackets, its notes transposed."""
    def note(m: re.Match) -> str:
        name = m[1]
        if transpose and name not in ("#", "b"):
            name = transpose_note(name, transpose, german=german)
        return name + (m[2] or "")

    return re.sub(r"\[(#|b|[A-Ha-h][#b]?)(m|-)?\]", note, title)


def _tempo(doc: Document) -> Optional[float]:
    """A bare front-matter number, as ``playorder.duration_seconds`` reads it."""
    text = (doc.tempo or "").strip()
    if re.fullmatch(r"\d+(?:[.,]\d+)?", text):
        return float(text.replace(",", ".")) or None
    return None


def _render(doc: Document, title: str, transpose: int,
            click: bool, german: bool) -> tuple[bytes, list[str]]:
    played, messages = play_order(doc)
    tempo = _tempo(doc)
    if tempo is None:
        tempo = DEFAULT_TEMPO
        messages.append(f"MIDI: no tempo number in the chart; using {tempo}")
    if not played:
        messages.append("MIDI: the chart has no bars to play")

    conductor = [(0, 0, _meta(0x51, min(0xFFFFFF, max(1, round(
        60_000_000 / tempo))).to_bytes(3, "big")))]
    clicks: list = []
    spans: list[list] = []      # [start, end, (chord notes, bass), tied]
    starts = _section_starts(doc)
    now = 0
    metre = None
    section = ""
    last: tuple = ((), None)

    def bar_of(sig: tuple[int, int]) -> tuple[int, int]:
        """``(beats, ticks)``; absurd signatures are capped."""
        num = min(sig[0], 64)
        return num, max(num, round(num * PPQ * 4 / sig[1]))

    def set_metre(sig: tuple[int, int]) -> None:
        nonlocal metre
        num, den = sig
        if sig != metre and den in (1, 2, 4, 8, 16, 32) and num < 256:
            conductor.append((now, 0, _meta(0x58, bytes(
                (num, den.bit_length() - 1, 96 // den, 8)))))
        metre = sig

    def click_bar(sig: tuple[int, int]) -> None:
        num, ticks = bar_of(sig)
        # 6/8, 9/8, 12/8 are felt in dotted beats
        group = 3 if sig[1] >= 8 and num > 3 and num % 3 == 0 else 1
        for beat in range(0, num, group):
            at = now + round(beat * ticks / num)
            clicks.extend(_notes(
                _DRUMS, (_LOW_BLOCK if beat else _HIGH_BLOCK,),
                80 if beat else 110, at, at + min(PPQ // 8, ticks // num)))

    if click and played:            # one bar of count-in
        set_metre(played[0].metre)
        click_bar(played[0].metre)
        now = bar_of(played[0].metre)[1]

    for bar in played:
        num, ticks = bar_of(bar.metre)
        set_metre(bar.metre)
        if bar.section and (bar.section != section or id(bar.bar) in starts):
            name = _marker(bar.section, transpose, german)
            conductor.append((now, 0, _meta(0x06, name.encode("utf-8"))))
        section = bar.section
        if bar.bar.length > 1:          # ``R8``: only the click goes on
            for _ in range(bar.bar.length):
                if click:
                    click_bar(bar.metre)
                now += ticks
            continue
        if click:
            click_bar(bar.metre)
        items = bar.items or [None]     # an empty bar carries on
        lengths = _lengths(items, ticks, num) if bar.items else [ticks]
        at = float(now)
        for item, length in zip(items, lengths):
            start, at = round(at), at + length
            end = round(at)
            if item is not None and item.rest:
                continue
            chord = item.chord if item is not None else None
            last = _sound(chord, last, transpose)
            if chord is not None and item.push in _PUSH:
                floor = spans[-1][0] + 1 if spans else 0
                start = max(floor, start - _PUSH[item.push])
                if spans:
                    spans[-1][1] = min(spans[-1][1], start)
            # ``C,^``: the tie leaves from the last stroke, not the chord
            stroke = item is not None and item.slash
            tied = bool(item is not None and item.tie
                        or bar.bar.tie_over and item is items[-1]
                        or stroke and spans and spans[-1][3])
            if spans and spans[-1][3] and not stroke and spans[-1][2] == last \
                    and spans[-1][1] == start:
                spans[-1][1], spans[-1][3] = end, tied     # ``^``: hold it
            else:
                spans.append([start, end, last, tied])
        now += ticks

    piano = [(0, 0, bytes((0xC0 | _PIANO, 0)))]     # acoustic grand
    bass = [(0, 0, bytes((0xC0 | _BASS, 33)))]      # fingered electric bass
    for start, end, (notes, low), _ in spans:
        if end <= start:                # hundreds of chords in one bar
            continue
        piano += _notes(_PIANO, notes, 68, start, end)
        if low is not None:
            bass += _notes(_BASS, (low,), 88, start, end)

    tracks = [_track(title or "chordc", conductor, now),
              _track("Chords", piano, now), _track("Bass", bass, now)]
    if click:
        tracks.append(_track("Click", clicks, now))
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQ)
    return header + b"".join(tracks), messages


def export_midi(source: str, settings: Settings,
                options: Optional[RenderOptions] = None,
                click: bool = False) -> tuple[bytes, list[str]]:
    """``(MIDI file, warnings)`` for chart source text.

    Transposition and target key work as for the PDF.  ``click`` adds a click
    track with a one-bar count-in.
    """
    opts = (options or RenderOptions()).validate()
    german = settings.german_read()
    doc = parse(source, german=german)
    transpose = opts.transpose
    if opts.key:
        transpose += key_offset(opts.key, opts.source_key or doc.key, german)
    return _render(doc, opts.title if opts.title is not None else doc.title,
                   transpose, click, german)
