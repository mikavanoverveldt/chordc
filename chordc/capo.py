"""Easiest capo: rank frets 0-7 by how open the chord shapes are.

The chords as written (after any transposition) are the sounding pitch, as
with ``capo_shapes``.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from dataclasses import replace

from .chord import MINOR, ChordStyle, note_to_pc, pc_to_name
from .compile import RenderOptions, key_offset
from .config import Settings, load_config
from .diagrams import lookup
from .layout import Layout
from .parser import ChordRow, parse

FRETS = range(8)
#: an open shape this much better beats one fret lower, not less
_PER_FRET = 0.02


def _level(chord, instrument: str) -> int:
    """0 open shape, 1 the first barre chords (F, Bm), 2 any other barre."""
    base = replace(chord, root=pc_to_name(note_to_pc(chord.root)), bass=None,
                   optional=False, marks=0)
    name = base.text(ChordStyle())
    plain = base.root + ("m" if base.quality == MINOR else "")
    frets = lookup(instrument, name) or lookup(instrument, plain) or ""
    if "0" in frets and all(f in "x0123" for f in frets):
        return 0
    return 1 if instrument == "guitar" and name in ("F", "Bm", "Bm7") else 2


def rank(source: str, settings: Settings,
         options: RenderOptions | None = None) -> list[dict]:
    """Every fret, easiest first: ``{"capo", "shapes": [{"name", "level"}]}``.

    Empty when the chart has no chords.
    """
    opts = options or RenderOptions()
    doc = parse(source, german=settings.german_read())
    chords = [item.chord for block in doc.blocks if isinstance(block, ChordRow)
              for bar in block.bars for item in bar.items
              if item.chord and item.chord.root]
    if not chords:
        return []
    transpose = opts.transpose
    if opts.key:
        transpose += key_offset(opts.key, opts.source_key or doc.key,
                                settings.german_read())
    instrument = settings.diagram_dict
    if instrument not in ("guitar", "ukulele", "mandolin"):
        instrument = "guitar"
    ranked = []
    for fret in FRETS:
        # the sheet's own transposition, so names are spelled as it prints them
        sheet = Layout(doc, settings, transpose=transpose,
                       key=opts.key or doc.key, capo=fret, capo_shapes=True,
                       spelling=opts.spelling or settings.spelling)
        uses: Counter = Counter()
        levels = {}
        for chord in chords:
            shape = replace(sheet._transposed(chord), optional=False, marks=0)
            name = sheet._chord_text(shape)
            uses[name] += 1
            levels[name] = _level(shape, instrument)
        # how often a barre comes round, plus how many of the shapes are one
        cost = (sum(levels[n] * k for n, k in uses.items()) / len(chords)
                + sum(levels.values()) / len(levels))
        ranked.append((cost + _PER_FRET * fret, fret, {
            "capo": fret,
            "shapes": [{"name": n, "level": levels[n]} for n in uses],
        }))
    return [entry for _cost, _fret, entry in sorted(ranked, key=lambda r: r[:2])]


def table(ranked: list[dict]) -> str:
    """The ranking as text for ``chordc capo``."""
    lines = []
    for entry in ranked:
        shapes = " ".join(s["name"] for s in entry["shapes"])
        barres = [s["name"] for s in entry["shapes"] if s["level"]]
        note = "barre: " + " ".join(barres) if barres else "all open"
        label = f"capo {entry['capo']}" if entry["capo"] else "no capo"
        lines.append(f"{label}   {shapes}   ({note})")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    from .cli import _read_input

    p = argparse.ArgumentParser(
        prog="chordc capo",
        description="Rank capo frets 0-7 by open-chord friendliness.")
    p.add_argument("input", metavar="FILE", help="chart file ('-' for stdin)")
    p.add_argument("--config", default=None, metavar="FILE",
                   help="YAML configuration file")
    args = p.parse_args(argv)
    try:
        ranked = rank(_read_input(args.input), load_config(args.config))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if not ranked:
        print("error: no chords found", file=sys.stderr)
        return 1
    sys.stdout.write(table(ranked))
    return 0
