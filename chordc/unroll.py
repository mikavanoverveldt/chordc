"""The chart written out in playing order (``--unroll``, SPEC 3.1).

``unroll`` rebuilds a ``Document`` from ``playorder.play_order``: written lines
stay lines, a line cut short by an ending or a jump is filled up by the bars
that follow, and repeat signs, endings and jump markers disappear.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Optional

from .parser import ChordRow, Document, PageBreak, SectionTitle, Warning
from .playorder import play_order

_JUMP_RE = re.compile(r"\bd\.?[cs]\b", re.I)


@dataclass
class _Line:
    """A written chord row with the blocks that travel with it."""

    row: ChordRow
    title: Optional[SectionTitle]       # the section it is in
    key: Optional[str]                  # ``[A]`` key in effect
    lead: list                          # between its title and it
    trail: list = field(default_factory=list)   # under it (lyrics, notes)


def _title_at(blocks: list, pick) -> Optional[int]:
    found = [i for i, b in enumerate(blocks) if isinstance(b, SectionTitle)]
    return pick(found) if found else None


def _split(doc: Document) -> tuple[list, list[_Line], list]:
    """``(blocks before the first line, lines, blocks after the last)``.

    Text under a line goes with it, up to the next section title.
    """
    head: list = []
    lines: list[_Line] = []
    gap: list = []
    title, key = None, doc.key
    for block in doc.blocks:
        if isinstance(block, PageBreak):    # the pages are laid out anew
            continue
        if not (isinstance(block, ChordRow) and block.bars):
            gap.append(block)
            continue
        k = _title_at(gap, max)
        if k is None:
            before, lead = gap, []
        else:
            before, title, lead = gap[:k], gap[k], gap[k + 1:]
        (lines[-1].trail if lines else head).extend(before)
        if block.delimiter:                 # ``<=``: its float is the title
            title = None
        key = block.key or key
        lines.append(_Line(block, title, key, lead))
        gap = []
    k = _title_at(gap, min)
    if not lines:
        return gap, lines, []
    lines[-1].trail.extend(gap[:k])
    return head, lines, gap[k:] if k is not None else []


def _sounding(played: list, at: list, k: int) -> list:
    """Items of played bar ``k``: ``%`` / ``%%`` stay only where they still
    say the same, else the chords they stand for are written out."""
    p = played[k]
    items = p.bar.items
    if p.items is items:
        return items
    sign = next((i for i in items if i.simile), None)
    if sign and sign.simile == 1:
        keep = k and played[k - 1].items is p.items
    else:       # the two bars of a ``%%``: keep both or neither
        first = k - 1 if sign else k
        keep = (first >= 2 and first + 1 < len(at)
                and at[first + 1] == at[first] + 1
                and all(played[j - 2].items is played[j].items
                        for j in (first, first + 1)))
    if keep:
        return items
    # spans of the written bar, so a click in the preview lands on it
    out = [replace(i, annotation=None, col_start=p.bar.col_start,
                   col_end=p.bar.col_end) for i in p.items]
    if sign and out:
        out[0].annotation = sign.annotation
        out[0].fermata = out[0].fermata or sign.fermata
    return out


def _followed(bars: list, messages: list) -> Optional[object]:
    """The bar whose D.C./D.S. ``play_order`` follows: the first one, passing
    over a D.S. it reported as having no segno."""
    lost = {int(m[1]) for m in (re.match(r"line (\d+): .*no segno", text)
                                for text in messages) if m}
    for bar in bars:
        found = _JUMP_RE.search(f"{bar.marker} {bar.end_marker}")
        if found and not (bar.line in lost and "s" in found[0].lower()):
            return bar
    return None


def unroll(doc: Document, nns: bool = False) -> Document:
    """``doc`` as one straight chart; unchanged when it already is one.

    ``nns``: numbers need the key reset after a jump even when the chart
    never named it.
    """
    played, messages = play_order(doc)
    warnings = list(doc.warnings)
    for message in messages:
        m = re.match(r"line (\d+): ", message)
        warnings.append(Warning(line=int(m[1]) if m else 1, col=1,
                                message=message[m.end() if m else 0:]))
    head, lines, tail = _split(doc)
    written = [(n, col, bar) for n, line in enumerate(lines)
               for col, bar in enumerate(line.row.bars)]
    index = {id(bar): i for i, (_, _, bar) in enumerate(written)}
    at = [index[id(p.bar)] for p in played]     # written position of each
    if at == list(range(len(written))):
        return replace(doc, warnings=warnings)

    followed = _followed([bar for _, _, bar in written], messages)
    # runs of bars of one written line, played left to right
    runs: list[list[int]] = []
    for k, i in enumerate(at):
        if runs and at[k - 1] < i and written[at[k - 1]][0] == written[i][0]:
            runs[-1].append(k)
        else:
            runs.append([k])

    blocks = list(head)
    room: Optional[ChordRow] = None     # a row cut short, to fill up
    capacity = 0
    title, key, metre = None, doc.key, played[0].metre
    for r, run in enumerate(runs):
        n, col, _ = written[at[run[0]]]
        line, row, first = lines[n], lines[n].row, col == 0
        bars = []
        for k in run:
            p, bar = played[k], played[k].bar
            last = k == len(played) - 1
            # a time signature is restated wherever the played metre changes
            sig = bar.timesig if at[k] == (at[k - 1] + 1 if k else 0) else None
            if p.metre != metre:
                sig = bar.timesig or "%d:%d" % p.metre
            metre = p.metre
            # a D.C./D.S. that could not be followed stays on the page
            signs = " ".join(
                t for t in (bar.marker, bar.end_marker)
                if t and _JUMP_RE.search(t) and bar is not followed)
            bars.append(replace(
                bar, items=_sounding(played, at, k), timesig=sig,
                timesig_inside=False, repeat_open=False, repeat_close=False,
                repeat_times=None, repeat_of=None, volta=None, volta_group=0,
                marker=signs or None, marker_kind="nav" if signs else None,
                marker_pos="end", end_marker=None, fine=False,
                indent=0 if bar.volta else bar.indent,
                double_close=last or (bar.double_close and not bar.fine),
                tie_over=bar.tie_over and not last
                and at[k + 1] == at[k] + 1))

        heading = None
        jumped = (run[0] and played[run[0] - 1].bar is followed
                  and at[run[0]] <= at[run[0] - 1])
        if line.title is not title or jumped:
            heading = title = line.title
        lead = line.lead if first else []
        floats = first and (row.float_left or row.float_right)
        # a chart that never named its key must not get a "[C]" printed
        restate = ((line.key or "C") != (key or "C")
                   and bool(line.key or nns))
        key = line.key
        if (room is not None and not (heading or lead or floats or restate)
                and len(room.bars) + len(bars) <= capacity):
            new = room
            new.bars.extend(bars)
        else:
            if heading:
                blocks.append(heading)
            blocks.extend(lead)
            capacity = len(row.bars)
            new = replace(
                row, bars=bars, key=(line.key or "C") if restate else None,
                float_left=row.float_left if first else None,
                float_right=row.float_right if first else None,
                delimiter=row.delimiter and first,
                spacers=row.spacers if len(bars) == len(row.bars) else 0,
                repeat_group=None, repeat_continues=False)
            blocks.append(new)

        # text under the line follows it, except halfway through a repeat
        # that stays on the same line
        whole = written[at[run[-1]]][1] == len(row.bars) - 1
        again = r + 1 < len(runs) and written[at[runs[r + 1][0]]][0] == n
        trail = [] if again and not whole else line.trail
        # a section without chords waits until the music moves past it
        onward = r + 1 == len(runs) or at[runs[r + 1][0]] == at[run[-1]] + 1
        if not onward:
            trail = trail[:_title_at(trail, min)]
        blocks.extend(trail)
        room = None if whole or trail else new

    return replace(doc, blocks=blocks + tail, warnings=warnings)
