"""Chord diagrams: built-in dictionaries + vector rendering.

Clean-room note: the dictionaries below were written from scratch from the
chord *names* (standard guitar/ukulele/mandolin fingerings that are common
knowledge); no data was copied from the reference implementation.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import product
from typing import Optional

from .chord import note_to_pc, parse_chord

# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------


@dataclass
class Diagram:
    name: str = ""
    frets: str = ""                     # e.g. "x32010"
    fingering: Optional[str] = None     # e.g. "032010"
    #: bass only: ``(string, fret or None, label)``, possibly two on a string
    dots: tuple = ()

    @property
    def strings(self) -> int:
        return len(self.frets)

    def positions(self) -> list[Optional[int]]:
        """Every fret the grid has to show (``None`` = muted)."""
        return [f for _s, f, _l in self.dots] or parse_frets(self.frets)


def parse_frets(frets: str) -> list[Optional[int]]:
    """``"x32010"`` -> ``[None, 3, 2, 0, 1, 0]`` (``None`` = muted)."""
    out: list[Optional[int]] = []
    for ch in frets:
        c = ch.lower()
        if c == "x":
            out.append(None)
        elif c.isdigit():
            out.append(int(c))
        else:
            out.append(int(c, 16))
    return out


# --------------------------------------------------------------------------
# Built-in dictionaries
# --------------------------------------------------------------------------

#: guitar: open-position chords
_GUITAR_OPEN = {
    "C": "x32010", "C7": "x32310", "Cmaj7": "x32000", "Cm7": "x35343",
    "C6": "x32210", "Cm": "x35543", "Cadd9": "x32030", "Csus2": "x30010",
    "Csus4": "x33010", "C7sus4": "x33310", "Cm7b5": "x3434x",
    "D": "xx0232", "D7": "xx0212", "Dmaj7": "xx0222", "Dm": "xx0231",
    "Dm7": "xx0211", "D6": "xx0202", "D5": "xx023x", "Dsus2": "xx0230",
    "Dsus4": "xx0233", "Dm6": "xx0201", "Dm7b5": "xx0111", "Daug": "xx0332",
    "E": "022100", "E7": "020100", "Emaj7": "021100", "Em": "022000",
    "Em7": "020000", "E6": "022120", "E5": "022xxx", "Esus4": "022200",
    "E7sus4": "020200", "Em6": "022020", "Em7b5": "010000", "Eaug": "032110",
    "F": "133211", "F7": "131211", "Fmaj7": "133210", "Fm": "133111",
    "Fm7": "131111", "F6": "133231", "F5": "133xxx", "Fsus4": "133311",
    "G": "320003", "G7": "320001", "Gmaj7": "320002", "Gm": "355333",
    "Gm7": "353333", "G6": "320000", "G5": "3x003x", "Gsus2": "300033",
    "Gsus4": "330013", "G7sus4": "330011", "Gm6": "3x233x", "Gaug": "321003",
    "A": "x02220", "A7": "x02020", "Amaj7": "x02120", "Am": "x02210",
    "Am7": "x02010", "A6": "x02222", "A5": "x022xx", "Asus2": "x02200",
    "Asus4": "x02230", "A7sus4": "x02030", "Am6": "x02212", "Am7b5": "x01010",
    "Aaug": "x03221", "Aadd9": "x02420",
    "B": "x24442", "B7": "x21202", "Bmaj7": "x24342", "Bm": "x24432",
    "Bm7": "x20202", "B6": "x24444", "B5": "x244xx", "Bsus4": "x24452",
    "Bm7b5": "x2323x", "Baug": "x2100x", "Bbdim7": "x12020",
    "Ab": "431114", "Abm": "431144", "Ab7": "461544", "Abm7": "464444",
    "A b": "431114",
    "Bb": "x13331", "Bbm": "x13321", "Bb7": "x13131", "Bbm7": "x13121",
    "Bbmaj7": "x13231", "Bb6": "x13333", "Bb5": "x133xx", "Bbsus4": "x13341",
    "Db": "x43121", "Dbm": "x42121", "Db7": "x4342x", "Dbm7": "x4444x",
    "Dbmaj7": "x43111", "Eb": "x68886", "Ebm": "x68876", "Eb7": "x68686",
    "Ebm7": "x68676", "Ebmaj7": "x68786", "Ebsus4": "x68896",
    "Gb": "244322", "Gbm": "244222", "Gb7": "242322", "Gbm7": "242222",
    "Gbmaj7": "243322", "Gb5": "244xxx",
    "F#": "244322", "F#m": "244222", "F#7": "242322", "F#m7": "242222",
    "F#maj7": "243322", "F#m7b5": "233242", "F#dim7": "230230",
    "C#": "x46664", "C#m": "x46654", "C#7": "x46464", "C#m7": "x46454",
    "C#maj7": "x46564", "C#m7b5": "x4545x",
    "G#": "466544", "G#m": "466444", "G#7": "464544", "G#m7": "464444",
    "G#maj7": "465544", "G#dim7": "456464",
    "D#": "x68886", "D#m": "x68876", "D#7": "x68686", "D#m7": "x68676",
    "A#": "x13331", "A#m": "x13321", "A#7": "x13131",
    "Adim7": "x01212", "Bdim7": "x23434", "Cdim7": "x34242", "Ddim7": "xx0131",
    "Edim7": "012020", "Fdim7": "xx0101", "Gdim7": "xx0103",
    "F#m(11)": "242200", "C6/9": "x32233",
    "NC": "xxxxxx",
}

_GUITAR_BARRE = {
    # root (6th string) -> (major, minor, 7, m7, maj7, 6, m6)
    "F": (1, 1, 1, 1, 1, 1, 1), "F#": (2, 2, 2, 2, 2, 2, 2),
    "Gb": (2, 2, 2, 2, 2, 2, 2), "G": (3, 3, 3, 3, 3, 3, 3),
    "Ab": (4, 4, 4, 4, 4, 4, 4), "G#": (4, 4, 4, 4, 4, 4, 4),
    "A": (5, 5, 5, 5, 5, 5, 5), "A#": (6, 6, 6, 6, 6, 6, 6),
    "Bb": (6, 6, 6, 6, 6, 6, 6), "B": (7, 7, 7, 7, 7, 7, 7),
    "C": (8, 8, 8, 8, 8, 8, 8), "C#": (9, 9, 9, 9, 9, 9, 9),
    "Db": (9, 9, 9, 9, 9, 9, 9), "D": (10, 10, 10, 10, 10, 10, 10),
    "D#": (11, 11, 11, 11, 11, 11, 11), "Eb": (11, 11, 11, 11, 11, 11, 11),
    "E": (12, 12, 12, 12, 12, 12, 12),
}

#: E-shape barre offsets from the barre fret
_E_SHAPE = {
    "": (0, 2, 2, 1, 0, 0),
    "m": (0, 2, 2, 0, 0, 0),
    "7": (0, 2, 0, 1, 0, 0),
    "m7": (0, 2, 0, 0, 0, 0),
    "maj7": (0, 2, 1, 1, 0, 0),
    "6": (0, 2, 2, 1, 2, 0),
    "m6": (0, 2, 2, 0, 2, 0),
}

#: A-shape barre (root on the 5th string), offsets relative to the barre
_A_SHAPE = {
    "": (None, 0, 2, 2, 2, 0),
    "m": (None, 0, 2, 2, 1, 0),
    "7": (None, 0, 2, 0, 2, 0),
    "m7": (None, 0, 2, 0, 1, 0),
    "maj7": (None, 0, 2, 1, 2, 0),
    "6": (None, 0, 2, 2, 2, 2),
    "m6": (None, 0, 2, 2, 1, 2),
}

#: ukulele (gCEA) - a small selection of common shapes
_UKULELE = {
    "C": "0003", "C7": "0001", "Cmaj7": "0002", "Cm": "0333", "Cm7": "3333",
    "D": "2220", "D7": "2223", "Dm": "2210", "Dm7": "2213", "Dmaj7": "2224",
    "E": "1402", "E7": "1202", "Em": "0432", "Em7": "0202", "Emaj7": "1302",
    "F": "2010", "F7": "2313", "Fm": "1013", "Fmaj7": "2413", "Fm7": "1313",
    "G": "0232", "G7": "0212", "Gm": "0231", "Gm7": "0211", "Gmaj7": "0222",
    "A": "2100", "A7": "0100", "Am": "2000", "Am7": "0000", "Amaj7": "1100",
    "B": "4322", "B7": "2322", "Bm": "4222", "Bm7": "2222", "Bmaj7": "3322",
    "Bb": "3211", "Bb7": "1211", "Bbm": "3111",
    "Eb": "3331", "Ebm": "3321", "Ab": "1343", "Abm": "1342",
    "F#": "3121", "F#m": "2120", "C#": "1114", "C#m": "1104",
    "G#": "5343", "G#m": "4342", "D#": "3331",
}

#: mandolin (GDAE, 4 courses) - common two/three finger shapes
_MANDOLIN = {
    "C": "0230", "C7": "3230", "Cm": "0133", "Cmaj7": "4230",
    "D": "x002", "D7": "2032", "Dm": "2001", "Dm7": "2031",
    "E": "x224", "E7": "1020", "Em": "0220", "Em7": "0020",
    "F": "x335", "F7": "5303", "Fm": "5301",
    "G": "0023", "G7": "0021", "Gm": "0313", "Gm7": "0311",
    "A": "2245", "A7": "0203", "Am": "2235", "Am7": "0230",
    "B": "4422", "B7": "4122", "Bm": "4421", "Bm7": "4221",
    "Bb": "3311", "Bb7": "3111", "Bbm": "3310",
    "Eb": "1131", "Ebm": "1130", "Ab": "1134", "Abm": "1133",
    "F#": "2232", "F#m": "x445", "C#": "1124", "C#m": "6674",
}

#: standard fingerings for guitar dictionary shapes, keyed by fret string
_GUITAR_FINGERS = {
    "x32010": "032010", "x32310": "032410", "x32000": "032000",
    "x35343": "013121", "x35543": "013421", "x32030": "021030",
    "x30010": "030010", "x33010": "034010",
    "xx0232": "000132", "xx0212": "000213", "xx0222": "000111",
    "xx0231": "000231", "xx0211": "000211", "xx0230": "000130",
    "xx0233": "000134",
    "022100": "023100", "020100": "020100", "021100": "031200",
    "022000": "023000", "020000": "020000", "022200": "023400",
    "133211": "134211", "131211": "131211", "133210": "134210",
    "133111": "134111", "131111": "131111",
    "320003": "320004", "320001": "320001", "320002": "320001",
    "355333": "134111", "353333": "131111", "320000": "210000",
    "330013": "230014",
    "x02220": "001230", "x02020": "002030", "x02120": "002130",
    "x02210": "002310", "x02010": "002010", "x02200": "001200",
    "x02230": "001240",
    "x24442": "012341", "x21202": "021304", "x24432": "013421",
    "x13331": "012341", "x13321": "013421", "x13131": "013141",
    "x13121": "013121",
    "244322": "134211", "244222": "134111", "242322": "131211",
    "242222": "131111",
    "x46664": "012341", "x46654": "013421", "x46464": "013141",
    "x46454": "013121",
    "466544": "134211", "466444": "134111", "464544": "131211",
    "464444": "131111",
    "x68886": "012341", "x68876": "013421",
}

DICTIONARIES = {
    "guitar": (_GUITAR_OPEN, _GUITAR_BARRE, _E_SHAPE, _A_SHAPE),
    "ukulele": (_UKULELE, {}, {}, {}),
    "mandolin": (_MANDOLIN, {}, {}, {}),
    "dadgad": ({}, {}, {}, {}),
}

#: open strings, low to high (guitar uses standard tuning)
_TUNINGS = {
    "guitar": ("E", "A", "D", "G", "B", "E"),
    "ukulele": ("G", "C", "E", "A"),
    "mandolin": ("G", "D", "A", "E"),
    "dadgad": ("D", "A", "D", "G", "A", "D"),
}

#: semitone intervals for the qualities that have a generated fallback
_QUALITY_TONES = {
    "": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10),
    "m7": (0, 3, 7, 10), "maj7": (0, 4, 7, 11),
    "6": (0, 4, 7, 9), "m6": (0, 3, 7, 9),
    "sus2": (0, 2, 7), "sus4": (0, 5, 7),
    "m7b5": (0, 3, 6, 10), "dim": (0, 3, 6), "dim7": (0, 3, 6, 9),
    "+": (0, 4, 8), "aug": (0, 4, 8), "5": (0, 7),
}


def _shape_tones(dictionary: str, name: str):
    """Return ``(tuning, chord_pcs, distinct)`` for a known chord, else None."""
    tuning = _TUNINGS.get(dictionary)
    if tuning is None:
        return None
    ch = parse_chord(name)
    if ch is None or not ch.root or ch.bass or ch.nc:
        return None
    tones = _QUALITY_TONES.get(ch.suffix or "")
    if tones is None:
        return None
    try:
        root_pc = note_to_pc(ch.root)
        open_pcs = [note_to_pc(note) for note in tuning]
    except ValueError:
        return None
    chord_pcs = {(root_pc + step) % 12 for step in tones}
    return open_pcs, chord_pcs, min(3, len(chord_pcs))


def _curated_shape_is_valid(dictionary: str, name: str, frets: str) -> bool:
    info = _shape_tones(dictionary, name)
    if info is None:
        return True
    open_pcs, chord_pcs, required = info
    parsed = parse_frets(frets)
    if len(parsed) != len(open_pcs):
        return False
    pcs = {(open_pcs[i] + f) % 12
           for i, f in enumerate(parsed) if f is not None}
    return pcs <= chord_pcs and len(pcs) >= required


@lru_cache(maxsize=1024)
def _generated_shape(dictionary: str, name: str) -> Optional[str]:
    """Find a playable low-position voicing for a missing dictionary entry.

    The dictionaries are curated, but they do not name every root/quality
    combination.  This small deterministic search fills the gaps: every string
    gets a chord tone (or is muted), the root must sound, and the winning
    voicing prefers open/low frets and a compact hand span.
    """
    info = _shape_tones(dictionary, name)
    if info is None:
        return None
    open_pcs, chord_pcs, _required = info
    try:
        root_pc = note_to_pc(parse_chord(name).root)
    except (AttributeError, ValueError):
        return None
    candidates = []
    for pc in open_pcs:
        frets = [f for f in range(10) if (pc + f) % 12 in chord_pcs]
        candidates.append([None] + frets)

    best = None
    for combo in product(*candidates):
        sounded = [f for f in combo if f is not None]
        if not sounded:
            continue
        played = [(open_pcs[i] + f) % 12
                  for i, f in enumerate(combo) if f is not None]
        if root_pc not in played:
            continue
        span = max(sounded) - min(sounded)
        if span > 4:
            continue
        missing = len(chord_pcs.difference(played))
        cost = (sum(sounded) * 0.7 + span * 3.0 + max(sounded) * 0.3
                + missing * 10.0 + combo.count(None) * 12.0)
        if dictionary != "ukulele" and played and played[0] != root_pc:
            cost += 4.0
        key = (cost, tuple(99 if f is None else f for f in combo))
        if best is None or key < best[0]:
            best = (key, combo)
    if best is None:
        return None
    # the search is bounded to frets 0-9, so one character per string
    return "".join("x" if f is None else str(f) for f in best[1])


def _barre_shape(name: str, root: str, quality: str) -> Optional[str]:
    """Build a barre chord for a root that has no open shape."""
    if root not in _GUITAR_BARRE:
        return None
    fret6, fret5 = _GUITAR_BARRE[root][0], _GUITAR_BARRE[root][0]
    # 6th-string (E shape) roots: E F F# G G#/Ab A A#/Bb B
    if root in ("E", "F", "F#", "Gb", "G", "G#", "Ab", "A", "A#", "Bb", "B"):
        offsets = _E_SHAPE.get(quality)
        if offsets is None:
            return None
        base = _GUITAR_BARRE[root][0]
        return "".join("x" if o is None else str(base + o) for o in offsets)
    offsets = _A_SHAPE.get(quality)
    if offsets is None:
        return None
    base = fret5
    return "".join("x" if o is None else str(base + o) for o in offsets)


def lookup(dictionary: str, name: str) -> Optional[str]:
    """Return a fret string for ``name`` from a built-in dictionary."""
    if dictionary not in DICTIONARIES or dictionary == "none":
        return None
    open_map, barre, _e, _a = DICTIONARIES[dictionary]
    if name in open_map and _curated_shape_is_valid(dictionary, name,
                                                    open_map[name]):
        return open_map[name]
    stripped = name.replace("\u266f", "#").replace("\u266d", "b")
    if stripped in open_map and _curated_shape_is_valid(
            dictionary, stripped, open_map[stripped]):
        return open_map[stripped]
    if dictionary == "guitar":
        frets = _barre_lookup(stripped)
        if frets:
            return frets
    return _generated_shape(dictionary, stripped)


def _barre_lookup(name: str) -> Optional[str]:
    import re
    m = re.fullmatch(r"([A-G](?:#|b)?)(.*)", name)
    if not m:
        return None
    root, rest = m.group(1), m.group(2)
    quality = {"": "", "m": "m", "7": "7", "m7": "m7", "maj7": "maj7",
               "M7": "maj7", "6": "6", "m6": "m6"}.get(rest)
    if quality is None:
        return None
    if root in _GUITAR_OPEN:
        return None
    return _barre_shape(name, root, quality)


# --------------------------------------------------------------------------
# Lookup used by the layout engine
# --------------------------------------------------------------------------


def _defined(doc, name: str, line: Optional[int]):
    """The definition of ``name`` in force at source ``line``.

    ``//``/``///`` definitions hold for the whole chart; ``////``/``/////``
    only from their line on.  A later definition replaces an earlier one only
    from its own line on.
    """
    defs = (doc.diagrams.get(name) or []) if doc is not None else []
    if line is None:
        return defs[-1] if defs else None
    before = [d for d in defs if d.line <= line]
    if before:
        return before[-1]
    chart = [d for d in defs if d.scope == "chart"]
    return chart[0] if chart else None


def get_diagram(doc, settings, chord, line: Optional[int] = None
                ) -> Optional[Diagram]:
    """Find the diagram for ``chord`` (a definition wins over the dictionary).

    Voicing marks (``D'``) look up the marked name first.  A chord with no
    definition and no dictionary entry has no diagram.
    """
    variants = [chord]
    if getattr(chord, "optional", False):
        # An optional chord renders as ``(Am7)``; its shape is still Am7.
        variants.append(replace(chord, optional=False))
    names = []
    for variant in variants:
        for name in (variant.text(), variant.text(None)):
            if name and name not in names:
                names.append(name)
    marks = "'" * getattr(chord, "marks", 0)
    if marks:
        names = [n + marks for n in names] + names
    dictionary = getattr(settings, "diagram_dict", "guitar")
    bass = dictionary in ("bass", "bass5")
    if bass:
        from . import bass_diagrams
    for name in names:
        d = _defined(doc, name, line)
        if d is not None and d.frets:
            if not bass:
                return Diagram(name=name, frets=d.frets,
                               fingering=d.fingering)
            shown = bass_diagrams.defined(name, d.frets, d.fingering, chord)
            if shown:
                return shown
    if bass:
        return bass_diagrams.arpeggio(dictionary, chord)
    return dictionary_diagram(dictionary,
                              [n for n in names if "'" not in n])


def dictionary_diagram(dictionary: str, names) -> Optional[Diagram]:
    for name in names:
        frets = lookup(dictionary, name)
        if frets:
            fingering = _GUITAR_FINGERS.get(frets) \
                if dictionary == "guitar" else None
            return Diagram(name=name, frets=frets, fingering=fingering)
    return None


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

_ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
          "XI", "XII", "XIII", "XIV", "XV"]
#: labels, markers and fingering use a bold sans
DIAGRAM_FONT = "Helvetica-Bold"
_DOT = "#333333"


def _plot(frets: list[Optional[int]]):
    """``(start, rows)``: 3-5 rows from the nut when every fret is <= 4,
    else from ``min(lowest fretted, highest - 2)``."""
    used = [f for f in frets if f]
    if not used:
        return 1, 3
    lo, hi = min(used), max(used)
    start = 1 if hi <= 4 else min(lo, hi - 2)
    return start, min(5, max(3, hi - start + 1))


def diagram_extent(d: Diagram, gap: float) -> tuple[float, float]:
    """``(width, height)`` of ``d`` drawn with string spacing ``gap``."""
    frets = parse_frets(d.frets)
    if len(frets) < 2:
        return 0.0, 0.0
    _start, rows = _plot(d.positions())
    return (len(frets) - 1) * gap, \
        gap * 0.9 + rows * gap * 1.5 + gap * (0.85 if d.fingering else 0.3)


def diagram_prims(prims, d: Diagram, x: float, y: float,
                  gap: float) -> float:
    """Append the primitives of ``d`` to ``prims``; return its height.

    ``x`` is the bass string, ``y`` the top of the x/o marker band (the top
    fret line is ``0.9 * gap`` below it), ``gap`` the string spacing
    (constant, so 4-string grids are narrower).
    """
    from .layout import Prim

    frets = parse_frets(d.frets)
    n = len(frets)
    if n < 2:
        return 0.0
    start, rows = _plot(d.positions())
    fgap = gap * 1.5
    width = (n - 1) * gap
    top = y + gap * 0.9
    height = rows * fgap
    md = {"role": "diagram", "diagram_strings": n}
    # fret lines and nut reach the outer edge of the first and last string
    left, right = x - gap * 0.05, x + width + gap * 0.025

    def text(tx, ty, s, size, align="center", color=_DOT):
        prims.append(Prim("text", tx, ty, text=s, font=DIAGRAM_FONT,
                          size=size, color=color, align=align, meta=md))

    def line(x1, y1, x2, y2, w):
        prims.append(Prim("line", x1, y1, x2=x2, y2=y2, line_width=w,
                          color=_DOT, meta=md))

    # a shape that reaches past fret 4 has no nut, even from fret 1
    nut = all(f is None or f <= 4 for f in d.positions())
    if nut:
        line(left, top - gap * 0.15, right, top - gap * 0.15, gap * 0.3)
    for r in range(rows + 1):
        fy = top + r * fgap
        line(left, fy, right, fy, gap * 0.05)
    # strings get thinner from the bass side
    for k in range(n):
        line(x + k * gap, top, x + k * gap, top + height,
             gap * max(0.05, 0.125 - 0.025 * k))
    for k, f in enumerate(frets):
        if (f is None or f == 0) and not d.dots:
            text(x + k * gap, top - gap * 0.4, "x" if f is None else "o",
                 gap * 0.66)
    # barres: strings sharing a finger number at the same fret
    fingering = (d.fingering or "")[:n].upper()
    r_dot = gap * 0.5
    barres: dict = {}
    for k, (f, ch) in enumerate(zip(frets, fingering)):
        if f and ch in "1234T":
            barres.setdefault((ch, f), []).append(k)
    for (_ch, f), ks in barres.items():
        if len(ks) < 2 or not start <= f < start + rows:
            continue
        cy = top + (f - start + 0.5) * fgap
        x1, x2 = x + ks[0] * gap, x + ks[-1] * gap
        prims.append(Prim("rect", x1, cy - r_dot, width=x2 - x1,
                          height=2 * r_dot, color=_DOT, fill=True,
                          line_width=0, meta=md))
    for k, f, label in d.dots or [(k, f, "") for k, f in enumerate(frets)]:
        if f and start <= f < start + rows:
            cy = top + (f - start + 0.5) * fgap
            prims.append(Prim("circle", x + k * gap, cy, width=r_dot,
                              color=_DOT, fill=True, line_width=0, meta=md))
            if label:
                text(x + k * gap, cy + gap * 0.3, label, gap * 0.82,
                     color="#ffffff")
        elif d.dots and not f:            # open or muted string
            text(x + k * gap, top - gap * 0.4,
                 label or "o", gap * 0.75)
    # position label: the bass-most fretted string's fret, beside its row
    if not nut:
        # a bass box names its first row, a chord shape its bass string's fret
        bass = start if d.dots else next(f for f in frets if f)
        label = _ROMAN[bass] if bass < len(_ROMAN) else str(bass)
        text(x - gap * 0.625, top + (bass - start) * fgap + gap * 1.075,
             label, gap * 0.9, align="right")
    for k, ch in enumerate(fingering):
        if ch != "0":
            text(x + k * gap, top + height + gap * 0.625, ch, gap * 0.66)
    return diagram_extent(d, gap)[1]
