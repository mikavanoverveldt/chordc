"""The bars of a chart in the order a band plays them.

``play_order`` expands repeats, endings, simile marks and one D.C./D.S. jump.
Repeats are not taken again after the jump unless it says ``con rep.``.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Optional

from .parser import Bar, ChordRow, Document, SectionTitle

#: stops nested ``x99`` repeats from exploding
MAX_BARS = 10_000

_METRE_RE = re.compile(r"\s*(\d{1,3})\s*[:/]\s*(\d{1,3})\s*")
_SIGN_RE = re.compile(
    r"d\.?([cs])\.?(?: al (fine|coda))?(?: (con|senza) rep\.?)?"
    r"|to coda|segno|coda|fine|[$\u00a7]|o", re.I)


@dataclass
class PlayedBar:
    bar: Bar                    # as written; flags and markers are on it
    items: list                 # what sounds: ``%`` / ``%%`` resolved
    row: ChordRow
    section: str                # title as written, "" before the first one
    pass_no: int                # 1 = first time this written bar is played
    metre: tuple[int, int]

    @property
    def line(self) -> int:
        """Source line (the first one of a multi-line repeat group)."""
        return self.bar.line

    @property
    def beats(self) -> float:
        """Length in quarter notes, the unit of ``tempo``; all of an ``R8``."""
        return self.bar.length * self.metre[0] * 4 / self.metre[1]


def _metre(text: Optional[str], fallback: tuple[int, int]) -> tuple[int, int]:
    m = _METRE_RE.fullmatch(text or "")
    if m and int(m[1]) and int(m[2]):
        return int(m[1]), int(m[2])
    return fallback


def _numbers(label: str) -> set[int]:
    """``1.-3.+5.`` -> ``{1, 2, 3, 5}``."""
    out: set[int] = set()
    for a, b in re.findall(r"(\d+)(?:\.-(\d+))?", label):
        lo = min(int(a[:3]), 99)
        out.update(range(lo, max(lo, min(int((b or a)[:3]), 99)) + 1))
    return out


def _times(bar: Bar) -> int:
    digits = re.sub(r"\D", "", bar.repeat_times or "")
    return min(int(digits[:3]), 99) if digits else 0


def _expand(bars: list[Bar], starts: set[int], repeats: bool,
            messages: list[str]) -> list[int]:
    """Bar indices with ``( )`` and endings applied.

    One forward walk: a repeat copies what is already in ``out``, so it cannot
    loop.  ``repeats=False`` plays every group once, with its last ending.
    """
    out: list[int] = []
    mark: dict[int, int] = {}           # bar index -> its position in ``out``
    opens: list[int] = []
    floor = 0                           # where a ``:|`` without ``(`` goes
    done: set[int] = set()              # closes already used by endings
    groups: set[int] = set()            # volta groups already handled

    def run(i: int) -> tuple[int, bool]:
        """End of the ending starting at ``i``; True when it is closed."""
        j = i
        while not bars[j].repeat_close:
            k = j + 1
            if k == len(bars) or k in starts or bars[k].repeat_open:
                return k, False
            if bars[k].volta and bars[k].volta_group != bars[i].volta_group:
                # closed by ``)``; the parser draws no ``:|`` here when an
                # earlier ending was still "on" at the ``(``
                return k, True
            j = k
        return j + 1, True

    def copies(start: int, endings: list, count: int) -> None:
        """Play ``count`` extra passes before the one already in ``out``."""
        at = mark.get(start, len(out))
        common = out[at:]
        size = len(common) + max((len(e) for e in endings), default=0)
        room = max(0, MAX_BARS - len(out)) // max(1, size)
        if repeats and count > room:
            messages.append("too many repeats; the play order is cut short")
        passes = range(min(count, room)) if repeats else ()
        out[at:] = [x for p in passes for x in
                    common + (endings[p] if endings else [])] + common

    i = 0
    while i < len(bars):
        bar = bars[i]
        if i in starts:
            floor = max(floor, i)
        if bar.repeat_open and i not in mark:
            opens.append(i)
        mark.setdefault(i, len(out))

        if bar.volta and bar.volta_group not in groups:
            chain = []                  # (numbers, first, end, closed)
            j = i
            while True:
                end, closed = run(j)
                numbers = _numbers(bars[j].volta)
                chain.append((numbers, j, end, closed))
                groups.add(bars[j].volta_group)
                if not (closed and end < len(bars) and end not in starts
                        and bars[end].volta and not bars[end].repeat_open
                        and bars[end].volta_group != bars[j].volta_group):
                    break
                after = _numbers(bars[end].volta)
                if after & numbers or min(after) < min(numbers):
                    break               # a new set of endings
                j = end
            numbers, last, end, closed = chain[-1]
            lone = len(chain) == 1
            if not lone or closed:      # else: a volta without any repeat
                start = opens.pop() if opens else floor
                times = max(_times(b) for b in bars[i:end])
                every = set().union(*(c[0] for c in chain))
                total = (times or max(every) + 1) if lone \
                    else max(times, max(every))
                earlier = chain if lone else chain[:-1]
                fallback = [] if lone else list(range(*earlier[-1][1:3]))
                picks = [next((list(range(a, b)) for n, a, b, _ in earlier
                               if p in n), fallback)
                         for p in range(1, total)]
                final, a, b, _ = chain[-1]
                if not lone and total in final:     # ``1.3.`` then ``2.4.``
                    own = [k for k in range(a, b)
                           if bars[k].volta == bars[a].volta]
                    picks = [own if p in final else pick
                             for p, pick in enumerate(picks, 1)]
                copies(start, picks, len(picks))
                floor = end if closed else last + 1
                # go on into the last ending, unless it is a lone one that
                # the last pass skips (``1.`` x1 plays it, ``1.`` x2 does not)
                if not lone or total in numbers:
                    if closed and (lone or not opens):
                        done.add(end - 1)
                    i = last
                else:
                    i = end
                continue

        out.append(i)
        # an old ending still "on" when ``( D 1.`` follows makes the parser
        # put a ``:|`` on D, which is not the end of D's repeat
        stale = (bar.repeat_open and bar.volta and i + 1 < len(bars)
                 and bars[i + 1].volta
                 and bars[i + 1].volta_group != bar.volta_group)
        if bar.repeat_close and i not in done and not stale:
            start = opens.pop() if opens else floor
            copies(start, [], (_times(bar) or 2) - 1)
            floor = i + 1
        i += 1
    return out


def _from(order: list[int], index: int) -> list[int]:
    """``order`` from the first time it reaches bar ``index`` or beyond."""
    return order[next((k for k, x in enumerate(order) if x >= index),
                      len(order)):]


def _through_last(order: list[int], index: int, include: bool = True) -> int:
    """Slice end at the last time bar ``index`` is played; ``include=False``
    for a sign that sits before the bar."""
    return len(order) - 1 - order[::-1].index(index) + include


def _jump(bars: list[Bar], starts: set[int], titled: int,
          messages: list[str]) -> list[int]:
    """The full order, following the first D.C./D.S. that has its target."""
    jumps, fines, segnos = [], set(), []
    to_coda, codas = [], []             # (bar index, sign sits after the bar)
    for i, bar in enumerate(bars):
        for text, after in ((bar.marker, bar.marker_pos != "start"),
                            (bar.end_marker, True)):
            for m in _SIGN_RE.finditer(text or ""):
                word = m[0].lower()
                if m[1]:
                    jumps.append((i, m[1].lower(), (m[2] or "").lower(),
                                  (m[3] or "").lower()))
                elif word == "fine":
                    fines.add(i)
                elif word == "to coda":
                    to_coda.append((i, after))
                elif word in ("o", "coda"):
                    codas.append((i, after))
                else:
                    segnos.append(i + after)

    full = _expand(bars, starts, True, messages)
    for j, letter, al, rep in jumps:
        name = f"line {bars[j].line}: D.{letter.upper()}."
        if j not in full:
            continue
        target = 0
        if letter == "s":
            found = [s for s in segnos if s <= j]
            if not found:
                messages.append(f"{name} has no segno before it; ignored")
                continue
            if len(found) > 1:
                messages.append(f"{name} has several segnos; using the first")
            target = found[0]
        order = full if rep == "con" else _expand(bars, starts, False, [])
        rest = _from(order, target)
        if al == "coda":
            # "To Coda" or else the first coda sign leaves; the last one lands
            leave = (to_coda or codas or [None])[0]
            land = sum(codas[-1]) if codas else 0
            if leave and land <= sum(leave):
                land = titled           # no sign there: the ``: Coda`` title
            if leave is None or land <= sum(leave) or leave[0] not in rest:
                messages.append(f"{name} al coda needs a 'To Coda' and a coda "
                                "sign after it; playing straight on")
            else:
                rest = (rest[:_through_last(rest, *leave)]
                        + _from(full, land))     # new music: repeats count
        else:
            fine = next((x for x in rest if x in fines), None)
            if fine is not None:
                rest = rest[:_through_last(rest, fine)]
            elif al == "fine":
                messages.append(f"{name} al fine has no 'fine'; "
                                "playing to the end")
        if j != jumps[-1][0]:
            messages.append(f"{name}: later D.C./D.S. signs are not followed")
        return full[:_through_last(full, j)] + rest
    return full


def play_order(doc: Document) -> tuple[list[PlayedBar], list[str]]:
    """``(bars as played, messages about signs that could not be followed)``."""
    bars: list[Bar] = []
    info: list[tuple] = []              # (row, section, metre) per written bar
    starts: set[int] = set()
    section = ""
    metre = _metre(doc.time_signature, (4, 4))
    for block in doc.blocks:
        if isinstance(block, SectionTitle):
            section = block.text
            starts.add(len(bars))
        elif isinstance(block, ChordRow):
            if block.delimiter:         # ``<=`` / ``>=``
                section = block.float_left or block.float_right or ""
                starts.add(len(bars))
            for bar in block.bars:
                metre = _metre(bar.timesig, metre)
                bars.append(bar)
                info.append((block, section, metre))

    sounding: list[list] = []
    for k, bar in enumerate(bars):
        marks = {it.simile for it in bar.items}
        # ``%%`` is an empty bar followed by the one holding the sign
        two = 2 in marks or (not bar.items and k + 1 < len(bars) and any(
            it.simile == 2 for it in bars[k + 1].items))
        if k and (two or 1 in marks):
            sounding.append(sounding[max(0, k - (2 if two else 1))])
        else:
            sounding.append(bar.items)

    messages: list[str] = []
    seen: Counter = Counter()
    played = []
    titled = next((k for k, (_, title, _) in enumerate(info)
                   if title.lower().startswith("coda")), 0)
    for i in _jump(bars, starts, titled, messages):
        seen[i] += 1
        row, title, sig = info[i]
        played.append(PlayedBar(bars[i], sounding[i], row, title, seen[i], sig))
    return played, list(dict.fromkeys(messages))


def duration_seconds(doc: Document,
                     default_tempo: Optional[float] = None) -> Optional[float]:
    """Playing time; None when neither the chart nor the caller has a tempo.

    Only a bare front-matter number counts (quarter notes per minute, SPEC
    5.1); ``Medium swing`` falls back to ``default_tempo``.
    """
    text = (doc.tempo or "").strip()
    tempo = (float(text.replace(",", "."))
             if re.fullmatch(r"\d+(?:[.,]\d+)?", text) else 0) or default_tempo
    if not tempo or tempo < 0:
        return None
    return sum(b.beats for b in play_order(doc)[0]) * 60 / tempo
