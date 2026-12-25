"""What the editor shows when a chord in the source is hovered."""

from __future__ import annotations

from dataclasses import replace
from typing import Optional

from . import api
from .chord import NNSStyle, note_to_pc, parse_chord, pc_to_name
from .chordshapes import intervals
from .config import Settings
from .diagrams import diagram_extent, diagram_prims, get_diagram
from .inline_lyrics import LyricLine
from .parser import ChordRow, parse
from .render_html import _prim_svg

_LETTERS = "CDEFGAB"
#: degree of the chord -> semitones above the root when unaltered
_PLAIN = {1: 0, 2: 2, 3: 4, 4: 5, 5: 7, 6: 9, 7: 11, 9: 2, 11: 5, 13: 9}
_INSTRUMENTS = {"guitar": "Guitar", "ukulele": "Ukulele",
                "mandolin": "Mandolin", "dadgad": "DADGAD"}
_GAP = 12.0


def _spell(root: str, degree: int, step: int) -> str:
    """The note ``step`` semitones up, on the letter its degree asks for."""
    letter = _LETTERS[(_LETTERS.index(root[0]) + degree - 1) % 7]
    pc = (note_to_pc(root) + step) % 12
    off = (pc - note_to_pc(letter) + 6) % 12 - 6
    if abs(off) > 1:        # nobody reads a double flat on a bandstand
        return pc_to_name(pc, off < 0)
    return letter + ("#" if off > 0 else "b" if off < 0 else "")


def _shown(note: str, german: bool) -> str:
    if german and note[0] == "B":
        note = {"B": "H", "Bb": "B"}.get(note, "H" + note[1:])
    return note.replace("#", "\u266f").replace("b", "\u266d")


def _interval(degree: int, step: int) -> str:
    off = (step - _PLAIN[degree] + 6) % 12 - 6
    return ("\u266d" * -off if off < 0 else "\u266f" * off) + str(degree)


def _diagram_svg(d) -> str:
    """The sheet's own diagram as SVG, inked in the surrounding text colour."""
    prims: list = []
    height = diagram_prims(prims, d, 0.0, 0.0, _GAP)
    width = diagram_extent(d, _GAP)[0]
    # equal margins: the fret number sits to the left of a high shape
    left, box = 2.8 * _GAP, width + 5.6 * _GAP
    body = "".join(_prim_svg(p, Settings()) for p in prims)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" '
            f'width="{box:.1f}" height="{height + 4:.1f}" '
            f'viewBox="{-left:.1f} -2 {box:.1f} {height + 4:.1f}">'
            f'{body.replace("#333333", "currentColor")}</svg>')


def chord_card(source: str, line: int, col: int,
               options: Optional[dict] = None,
               base: Optional[Settings] = None) -> dict:
    """The chord under 1-based ``line``/``col`` of ``source``, or ``ok: False``.

    Notes and degree are those of the chord as written; only the diagram
    follows capo shapes, like the sheet.
    """
    none = {"ok": False}
    if not isinstance(source, str) or not isinstance(line, int) \
            or not isinstance(col, int):
        return none
    spans: list = []
    api._tokenize(source, spans, [])
    span = next((s for s in spans if s["type"] == "chord" and s["line"] == line
                 and s["col"] <= col < s["col_end"]), None)
    if span is None:
        return none
    settings, render = api._split_options(dict(options or {}), base)
    german = settings.german_read()
    name = span["text"].rstrip("'")
    chord = parse_chord(name, german)
    if chord is None or chord.nc or not chord.root:
        return none
    chord = replace(chord, marks=len(span["text"]) - len(name))
    doc = parse(source, german=german)

    key = doc.key or render.source_key or render.key
    for block in doc.blocks:
        if isinstance(block, (ChordRow, LyricLine)) and block.key and block.line <= line:
            key = block.key
    degree = None
    if key:
        try:
            key_pc = note_to_pc(key, german)
        except ValueError:
            key = None
        else:
            plain = replace(chord, optional=False, bass=None)
            roman = plain.to_nns(key_pc, NNSStyle(numerals="roman",
                                                  minor="lowercase"))
            degree = {"roman": _shown_degree(roman), "key": key}

    notes = [{"note": _shown(_spell(chord.root, d, s), german),
              "interval": _interval(d, s)} for d, s in intervals(chord.suffix)]

    diagram = None
    dictionary = settings.diagram_dict
    if dictionary != "none":
        capo = doc.capo if render.capo_shapes else None
        shape = chord.transposed(-capo, german=False) if capo else chord
        found = get_diagram(doc, settings, shape, line)
        bass_left_out = False
        if found is None and shape.bass:
            found = get_diagram(doc, settings, replace(shape, bass=None), line)
            bass_left_out = found is not None
        instrument = _INSTRUMENTS.get(dictionary, dictionary)
        label = [instrument]
        if capo:
            label.append(f"capo {capo}: {shape.text(german=german)} shape")
        if bass_left_out:
            label.append("bass note not in shape")
        if found is None:
            label = [f"No {instrument} shape for this chord"]
        diagram = {"label": " \u00b7 ".join(label),
                   "svg": _diagram_svg(found) if found else "",
                   "frets": found.frets if found else ""}

    return {
        "ok": True,
        "start": span["col"] - 1,
        "end": span["col_end"] - 1,
        "name": chord.text(german=german),
        "notes": notes,
        "bass": _shown(chord.bass, german) if chord.bass else None,
        "degree": degree,
        "diagram": diagram,
    }


def _shown_degree(text: str) -> str:
    """Display signs for the accidental in front of a degree."""
    return {"b": "\u266d", "#": "\u266f"}.get(text[:1], text[:1]) + text[1:]
