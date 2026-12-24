"""A key per song per set: what a compilation keeps for one of its songs.

A compilation's chart entry may hold ``key`` (the key the set plays it in) or,
for a chart that names no key, ``transpose`` (semitones from the file).  The
chart file is never written.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

from .. import api
from ..compile import _KEY_RE, compile_document, key_offset
from ..parser import parse


def stored_key(chart: dict) -> dict:
    """The valid key fields of a stored or submitted chart entry, else ``{}``."""
    key, shift = chart.get("key"), chart.get("transpose")
    if isinstance(key, str) and _KEY_RE.match(key.strip()):
        return {"key": key.strip()}
    if type(shift) is int and -48 <= shift <= 48:
        return {"transpose": shift}
    return {}


def kept_key(source: str, options: dict, settings) -> dict:
    """What to keep so that ``source`` stays in the key ``options`` shows it in."""
    settings, render = api._split_options(options, settings)
    # Write the key the way it will be read back.
    settings = settings.merged({"note_writing": settings.note_reading})
    german = settings.german_read()
    doc = parse(source, german=german)
    if doc.key:
        # Capo shapes are how a key is played, not which key it sounds in.
        _, result = compile_document(doc, settings,
                                     replace(render, capo_shapes=False))
        kept = stored_key({"key": result.metadata.get("sheet_key")})
        if kept:
            return kept
    shift = render.transpose
    if render.key:
        shift += key_offset(render.key, render.source_key or doc.key, german)
    return {"transpose": int(math.fmod(shift, 12))}
