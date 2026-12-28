"""Tap a chord for its shape: where the chords sit on the sheet, and for each
chord its notes and a diagram per instrument.
"""

from __future__ import annotations

import re
from dataclasses import replace
from types import SimpleNamespace

from .chord import Chord, note_to_pc, pc_to_name
from .diagrams import _DOT, diagram_extent, diagram_prims, get_diagram
from .render_html import _prim_svg

INSTRUMENTS = ("guitar", "ukulele", "mandolin")

_SUFFIX_RE = re.compile(r"m7b5|dim7|dim|maj|sus2|sus4|sus|alt|add[b#]?(?:13|11|[1-79])"
                        r"|/9|m|\+|[b#]?(?:13|11|9|7|6|5|4|2)")
#: semitones of the major or perfect interval of each degree
_DEGREES = {1: 0, 2: 2, 3: 4, 4: 5, 5: 7, 6: 9, 7: 11, 9: 14, 11: 17, 13: 21}
_ALTER = {"b": -1, "#": 1}


def intervals(suffix: str) -> list[tuple[int, int]]:
    """``(degree, semitones)`` of every chord tone of a canonical suffix."""
    tones = {(1, 0), (3, 4), (5, 7)}
    major_seven = False

    def drop(degree):
        for tone in [t for t in tones if t[0] == degree]:
            tones.remove(tone)

    def put(degree, alter=0):
        tones.add((degree, _DEGREES[degree] + alter))

    def seventh():
        if not any(d == 7 for d, _ in tones):
            put(7, 0 if major_seven else -1)

    for index, token in enumerate(_SUFFIX_RE.findall(suffix)):
        if token in ("m", "dim", "dim7", "m7b5"):
            drop(3)
            put(3, -1)
            if token != "m":
                drop(5)
                put(5, -1)
            if token == "dim7":
                put(7, -2)
            elif token == "m7b5":
                put(7, -1)
        elif token == "+":
            drop(5)
            put(5, 1)
        elif token == "maj":
            major_seven = True
        elif token.startswith("sus") or (index == 0 and token in ("2", "4")):
            drop(3)
            put(2 if token.endswith("2") else 4)
        elif token == "alt":
            drop(5)
            seventh()
            for degree, alter in ((5, -1), (5, 1), (9, -1), (9, 1)):
                put(degree, alter)
        elif token.startswith("add"):
            put(int(token.lstrip("adb#")), _ALTER.get(token[3], 0))
        elif token == "/9":
            put(9)
        else:
            alter = _ALTER.get(token[0], 0)
            degree = int(token.lstrip("b#"))
            if degree == 5:
                if index == 0 and not alter:
                    drop(3)                          # power chord
                else:
                    drop(5)
                    put(5, alter)
            elif degree == 6:
                put(degree, alter)
            elif degree in (2, 4):                   # "m2": beside the third
                put(degree + 7, alter)
            elif degree == 7:
                seventh()
            else:                                    # 9, 11, 13
                # "69" adds a ninth to a sixth chord, without a seventh
                if not alter and not any(d == 6 for d, _ in tones):
                    seventh()
                    if degree == 13:
                        put(9)
                    if degree == 11:
                        put(9)
                put(degree, alter)
    if any(d == 9 and s != 14 for d, s in tones):
        tones.discard((9, 14))                       # "13b9" has one ninth
    if major_seven:
        seventh()                                    # "maj" alone is maj7
    return sorted(tones)


def chord_notes(chord: Chord, german: bool = False) -> list[str]:
    """The notes of ``chord``, spelled from its root (C# -> C# E# G#)."""
    letters = "CDEFGAB"
    root_pc = note_to_pc(chord.root)
    out = []
    for degree, semitones in intervals(chord.suffix):
        pc = (root_pc + semitones) % 12
        root = "B" if chord.root[0] == "H" else chord.root[0]
        letter = letters[(letters.index(root) + degree - 1) % 7]
        alter = (pc - note_to_pc(letter) + 6) % 12 - 6
        if abs(alter) > 1:  # double sharps and flats help nobody on stage
            note = pc_to_name(pc, alter < 0)
        else:
            note = letter + {-1: "b", 0: "", 1: "#"}[alter]
        out.append(_sign(chord._styled_note(note, german)))
    return list(dict.fromkeys(out))  # "11sus" names the fourth twice


def _sign(text: str) -> str:
    return text[:1] + text[1:].replace("b", "\u266d").replace("#", "\u266f")


def _svg(d, settings) -> str:
    gap = 10.0
    prims: list = []
    diagram_prims(prims, d, 0.0, 0.0, gap)
    width, height = diagram_extent(d, gap)
    side = 3.0 * gap  # room for the position numeral, mirrored to stay centred
    body = "".join(_prim_svg(p, settings) for p in prims)
    box, zoom = width + 2 * side, 1.7  # read at arm's length, off a stand
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{box * zoom:g}"'
            f' height="{height * zoom:g}" viewBox="{-side:g} 0 {box:g}'
            f' {height:g}" aria-hidden="true">'
            f'{body.replace(_DOT, "currentColor")}</svg>')


def _simpler(suffix: str):
    """The chord a player falls back to when there is no shape, or ``None``."""
    if m := re.fullmatch(r"(m|maj|)(9|11|13)", suffix):
        if m[1]:
            return m[1] + "7"
        return "7sus4" if m[2] == "11" else "7"
    if m := re.fullmatch(r"(m?)(?:add(?:2|4|9|11)|69|6/9)", suffix):
        return m[1]
    return "7" if re.fullmatch(r"7\(?(?:[b#](?:9|11|13))+\)?", suffix) else None


def _shape(lay, instrument: str, own: str, chord: Chord, line: int):
    # the chart's own definitions belong to the chart's instrument
    doc = lay.doc if instrument == own else None
    settings = SimpleNamespace(diagram_dict=instrument)
    root_position = replace(chord, bass=None)
    tries = [chord, root_position]
    if (suffix := _simpler(chord.suffix)) is not None:
        tries.append(replace(root_position, suffix=suffix))
    for tried in tries:
        d = get_diagram(doc, settings, tried, line)
        if d is not None and set(d.frets.lower()) != {"x"}:
            of = "" if tried == chord else _name(lay, tried)
            return {"frets": d.frets, "of": of, "svg": _svg(d, lay.s)}
    return None


def _name(lay, chord: Chord) -> str:
    """The symbol with the sheet's spellings and real flat and sharp signs."""
    return "".join(t for t, _ in chord.parts(lay.chord_style,
                                             german=lay.s.german_write()))


def _describe(lay, chord: Chord, line: int, own: str, instruments) -> dict:
    german = lay.s.german_write()

    chord = replace(chord, optional=False)
    item = {
        "name": _name(lay, chord),
        "notes": chord_notes(chord, german),
        "bass": _sign(chord._styled_note(chord.bass, german)),
        "shapes": {i: _shape(lay, i, own, chord, line) for i in instruments},
    }
    if lay.capo_shapes:  # the sheet names the shapes: also say what sounds
        sounding = chord.transposed(lay.capo, lay.key_prefer_flats)
        item["sounds"] = {"capo": lay.capo, "name": _name(lay, sounding),
                          "notes": chord_notes(sounding, german)}
    return item


def chord_shapes(lay, result) -> dict:
    """``spots`` (boxes in points, top-left origin) index into ``chords``."""
    dictionary = lay.s.diagram_dict
    own = "guitar" if dictionary == "none" else dictionary
    instruments = INSTRUMENTS if own in INSTRUMENTS else (own, *INSTRUMENTS)
    drawn = {id(prim): rest for prim, *rest in lay.chord_spots}
    settings = SimpleNamespace(diagram_dict=own)
    chords: list = []
    seen: dict = {}
    spots = []
    for number, page in enumerate(result.pages):
        for p in page.prims:
            if id(p) not in drawn:
                continue
            chord, line, width = drawn[id(p)]
            if chord is None or not chord.root or p.size <= 0:
                continue
            # a definition can change further down the chart
            key = (chord, *(d and d.frets for d in (
                get_diagram(lay.doc, settings, c, line)
                for c in (chord, replace(chord, bass=None)))))
            if key not in seen:
                seen[key] = len(chords)
                chords.append(_describe(lay, chord, line, own, instruments))
            spots.append({"page": number, "x": round(p.x, 2),
                          "y": round(p.y - 0.8 * p.size, 2),
                          "w": round(width, 2), "h": round(p.size, 2),
                          "chord": seen[key]})
    return {"instrument": own, "spots": spots, "chords": chords}
