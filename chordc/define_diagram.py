"""What the editor's "Edit diagram" dialog needs about one chord.

``voicing`` finds the chord at a source position and returns the shape the
sheet draws for it, a few ready-made shapes, and where the ``///`` line goes.
The dialog fills in the shape; names for the clicked notes are worked out in
the page from ``QUALITIES``.
"""

from __future__ import annotations

import re
from dataclasses import replace
from itertools import groupby, product
from typing import Optional

from . import api
from .chord import note_to_pc, parse_chord
from .compile import compile_document
from .diagrams import _defined, dictionary_diagram, get_diagram
from .parser import _diagram_shape, parse, split_front_matter

#: ``(suffix, intervals, intervals a voicing may leave out)``, common first
QUALITIES = [
    ("", (0, 4, 7), ()), ("m", (0, 3, 7), ()),
    ("7", (0, 4, 7, 10), (7,)), ("m7", (0, 3, 7, 10), (7,)),
    ("maj7", (0, 4, 7, 11), (7,)), ("sus4", (0, 5, 7), ()),
    ("sus2", (0, 2, 7), ()), ("5", (0, 7), ()),
    ("6", (0, 4, 7, 9), (7,)), ("m6", (0, 3, 7, 9), (7,)),
    ("add9", (0, 2, 4, 7), (7,)), ("9", (0, 2, 4, 7, 10), (7,)),
    ("m9", (0, 2, 3, 7, 10), (7,)), ("maj9", (0, 2, 4, 7, 11), (7,)),
    ("dim", (0, 3, 6), ()), ("dim7", (0, 3, 6, 9), ()),
    ("m7b5", (0, 3, 6, 10), ()), ("+", (0, 4, 8), ()),
    ("7sus4", (0, 5, 7, 10), (7,)), ("madd9", (0, 2, 3, 7), (7,)),
    ("6/9", (0, 2, 4, 7, 9), (7,)), ("mmaj7", (0, 3, 7, 11), (7,)),
    ("11", (0, 2, 4, 5, 7, 10), (2, 4, 7)),
    ("m11", (0, 2, 3, 5, 7, 10), (2, 7)),
    ("13", (0, 2, 4, 7, 9, 10), (2, 7)),
    ("maj13", (0, 2, 4, 7, 9, 11), (2, 7)),
    ("m13", (0, 2, 3, 7, 9, 10), (2, 7)),
    ("9sus4", (0, 2, 5, 7, 10), (7,)), ("7b5", (0, 4, 6, 10), ()),
    ("+7", (0, 4, 8, 10), ()), ("7b9", (0, 1, 4, 7, 10), (7,)),
    ("7#9", (0, 3, 4, 7, 10), (7,)),
    ("maj7#11", (0, 4, 6, 7, 11), (7,)), ("7#11", (0, 4, 6, 7, 10), (7,)),
]
_ALIASES = {"sus": "sus4", "4": "sus4", "2": "add9", "add2": "add9",
            "7#5": "+7"}

#: open strings as MIDI notes, in the order a shape is written
_TUNINGS = {
    "guitar": (40, 45, 50, 55, 59, 64),
    "ukulele": (67, 60, 64, 69),
    "mandolin": (55, 62, 69, 76),
    "dadgad": (38, 45, 50, 55, 57, 62),
}


def _fingers(frets) -> int:
    """Fingers ``frets`` takes: one may lie across the lowest fret, and one
    across three or more neighbouring strings higher up (``x32333``)."""
    fretted = [f for f in frets if f]
    if not fretted:
        return 0
    low = min(fretted)
    if min(frets[frets.index(low):]) < low:
        return len(fretted)
    count = 1
    for fret, run in groupby(frets):
        if fret > low:
            strings = len(list(run))
            count += 1 if strings > 2 else strings
    return count


def _generate(tuning, bass: Optional[int], needed: set, allowed: set) -> list:
    """Up to five ``(position, frets)`` spread along the neck; position 0 is an
    open shape.  ``bass`` is the pitch class the lowest note must have."""
    found: dict = {}
    # (muted bass strings, muted top strings): four strings always sound
    spare = len(tuning) - 4
    mutes = [(low, high) for low in range(spare + 1)
             for high in range(min(1, spare - low) + 1)]
    for base in range(1, 11):
        choices = [[f for f in (0, *range(base, base + 4))
                    if (pitch + f) % 12 in allowed] for pitch in tuning]
        for low, high in mutes:
            end = len(tuning) - high
            for combo in product(*choices[low:end]):
                pitches = [p + f for p, f in zip(tuning[low:], combo)]
                pcs = {p % 12 for p in pitches}
                if not needed <= pcs or _fingers(combo) > 4 \
                        or (bass is not None and min(pitches) % 12 != bass):
                    continue
                fretted = [f for f in combo if f] or [0]
                position = min(fretted) if max(fretted) > 4 else 0
                if position and 0 in combo:
                    continue        # open strings beside a hand up the neck
                span = max(fretted) - min(fretted)
                cost = ((low + high) * 2 + _fingers(combo)
                        + span * 1.5 + (2 if span > 2 else 0)
                        + len(allowed - pcs) * 3)
                frets = ("x" * low + "".join(format(f, "x") for f in combo)
                         + "x" * high)
                if position not in found or (cost, frets) < found[position]:
                    found[position] = (cost, frets)
    chosen: list = []
    best = min((cost for cost, _ in found.values()), default=0)
    for position, (cost, frets) in sorted(found.items(), key=lambda i: i[1]):
        if len(chosen) < 5 and cost <= best + 8 \
                and all(abs(position - p) > 1 for p, _ in chosen):
            chosen.append((position, frets))
    return sorted(chosen)


def _suffix(chord) -> str:
    """``chord.suffix`` as :data:`QUALITIES` spells it."""
    suffix = re.sub(r"[()]", "", chord.suffix or "")    # ``C7(b9)``
    return _ALIASES.get(suffix, suffix)


def _ready_made(chord, dictionary: str) -> list:
    suffix = _suffix(chord)
    quality = next((q for q in QUALITIES if q[0] == suffix), None)
    if quality is None:
        return []
    root = note_to_pc(chord.root)
    tones = {(root + step) % 12 for step in quality[1]}
    needed = tones - {(root + step) % 12 for step in quality[2]}
    bass = note_to_pc(chord.bass) if chord.bass else root
    # a ukulele's high G makes "lowest note" meaningless for a plain chord
    if dictionary == "ukulele" and not chord.bass:
        bass = None
    return [{"label": "Open" if "0" in frets else
             f"Fret {min(int(f, 16) for f in frets if f != 'x')}",
             "frets": frets, "fingering": None}
            for _position, frets in _generate(
                _TUNINGS[dictionary], bass, needed,
                tones | ({bass} if chord.bass else set()))]


def _on_diagram_line(text: str, column: int):
    """``(name, end of the name)`` for the ``//`` entry at ``column``."""
    head = re.match(r"\s*/{2,5}\s*(?:def)?", text, re.I)
    entry = None
    for token in re.finditer(r"\S+", text[head.end():]):
        start, end = (head.end() + n for n in token.span())
        if not _diagram_shape(token.group()):
            if entry and start > column:
                break
            entry = (token.group(), end)
    return entry


def _replace_shape(text: str, definition) -> Optional[tuple[str, str]]:
    """``text`` around the shape that ``definition`` was read from."""
    head = re.match(r"\s*/{2,5}\s*(?:def)?", text, re.I)
    name, found = None, None
    for token in re.finditer(r"\S+", text[head.end():]):
        shape = _diagram_shape(token.group())
        if not shape:
            name = token.group()
        elif name == definition.chord \
                and shape == (definition.frets, definition.fingering):
            start, end = (head.end() + n for n in token.span())
            found = (text[:start], text[end:])
    return found


def _dot_edit(doc, lines: list, line: int, end: int,
              german: bool) -> Optional[dict]:
    """The ``.`` that shows the diagram of the chord ending at ``end``, or
    None when it has one already or a dot there would not parse."""
    text = lines[line - 1]
    if text[end:].startswith("]"):
        end += 1                    # ``[C]. `` not ``[C.]``
    if text[end:].startswith("."):
        return None
    dotted = list(lines)
    dotted[line - 1] = text[:end] + "." + text[end:]
    if len(parse("\n".join(dotted), german=german).warnings) \
            > len(doc.warnings):
        return None
    return {"line": line, "before": text[:end], "after": text[end:],
            "insert": False}


def _new_line(lines: list, source: str, name: str) -> dict:
    """A ``///`` line after the definitions at the top of the chart."""
    at = split_front_matter(source)[2]
    after_definitions = None
    while at < len(lines) and (lines[at].strip()[:1] in ("", "#")
                               or lines[at].strip().startswith("//")):
        if lines[at].strip().startswith("//"):
            after_definitions = at + 1
        at += 1
    if after_definitions is not None:
        at = after_definitions
    spaced = after_definitions is None and at < len(lines)
    return {"line": at + 1, "before": f"/// {name} ",
            "after": "\n" if spaced else "", "insert": True}


def voicing(source: str, line: int, column: int,
            options: Optional[dict] = None, settings=None) -> dict:
    """The chord at ``line`` (1-based), ``column`` (0-based) and its shapes.

    Raises ``ValueError`` when there is no chord there.
    """
    settings, render = api._split_options(dict(options or {}), settings)
    lines = source.split("\n")
    if not 1 <= line <= len(lines):
        raise ValueError("No chord here")
    text = lines[line - 1]
    on_definition = text.lstrip().startswith("//")
    dot = None
    if on_definition:
        entry = _on_diagram_line(text, column)
        word, name_end = entry if entry else ("", 0)
    else:
        spans = [s for s in api.tokens(source)["spans"]
                 if s["type"] == "chord" and s["line"] == line
                 and s["col"] - 1 <= column <= s["col_end"] - 1]
        # between two chords (``C_G``) the one that starts here wins
        span = max(spans, key=lambda s: s["col"], default=None)
        word = span["text"].rstrip("?") if span else ""
    marks = len(word) - len(word.rstrip("'"))
    chord = parse_chord(word[:len(word) - marks], settings.german_read()) \
        if word else None
    if chord is None or chord.nc or chord.blank or not chord.root:
        raise ValueError("Put the cursor on a chord first")
    chord = replace(chord, optional=False)

    doc = parse(source, german=settings.german_read())
    layout = compile_document(doc, settings, render)[0]
    if on_definition:
        name, shown_as = word, chord
    else:
        shown_as = replace(layout._transposed(chord), marks=marks)
        name = shown_as.text() + "'" * marks
        end = span["col_end"] - 1
        if not text.lstrip().startswith(".."):
            dot = _dot_edit(doc, lines, line, end, settings.german_read())

    definition = _defined(doc, name, line)
    edit = None
    if definition is not None:
        around = _replace_shape(lines[definition.line - 1], definition)
        if around:
            edit = {"line": definition.line, "before": around[0],
                    "after": around[1], "insert": False}
    elif on_definition:
        edit = {"line": line, "before": text[:name_end] + " ",
                "after": text[name_end:], "insert": False}
    if edit is None:
        edit = _new_line(lines, source, name)

    dictionary = settings.diagram_dict
    if dictionary not in _TUNINGS:
        dictionary = "guitar"
    current = get_diagram(doc, settings, shown_as, line)
    if current and len(current.frets) != len(_TUNINGS[dictionary]):
        # the chart's own shape says which instrument it is for
        dictionary = next((k for k, t in _TUNINGS.items()
                           if len(t) == len(current.frets)), dictionary)

    voicings = []
    if definition is not None \
            and len(definition.frets) == len(_TUNINGS[dictionary]):
        voicings.append({"label": "In this chart", "frets": definition.frets,
                         "fingering": definition.fingering})
    built_in = dictionary_diagram(dictionary, [name.rstrip("'")])
    if built_in:
        voicings.append({"label": "Built-in", "frets": built_in.frets,
                         "fingering": built_in.fingering})
    voicings += _ready_made(shown_as, dictionary)
    seen: set = set()
    voicings = [v for v in voicings if v["frets"].lower() not in seen
                and not seen.add(v["frets"].lower())]

    return {
        "ok": True,
        "name": name,
        "written": word,
        # the name the clicked notes are expected to make
        "target": ("B" if shown_as.root == "H" else shown_as.root)
        + _suffix(shown_as)
        + (f"/{shown_as.bass}" if shown_as.bass else ""),
        "instrument": dictionary,
        "tuning": list(_TUNINGS[dictionary]),
        "qualities": QUALITIES,
        "current": {"frets": current.frets, "fingering": current.fingering}
        if current and len(current.frets) == len(_TUNINGS[dictionary])
        else None,
        "voicings": voicings[:7],
        "edit": edit,
        "dot": dot,
        "diagramsOff": not layout.show_diagrams,
    }
