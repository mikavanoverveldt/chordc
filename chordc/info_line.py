"""The "Key G · 4/4 · Shuffle · Capo 2" line under the header."""

from __future__ import annotations


def info_line_text(lay, source_key: str) -> str:
    """Join what the chart declares; absent fields are left out.

    The key is the sounding one: it follows transposition, but capo shapes
    (which lower the written chords) do not move it.
    """
    key = ""
    if source_key:
        shift = lay.capo if lay.capo_shapes else 0
        lay.transpose += shift
        key = "Key " + lay.sheet_key(source_key)
        lay.transpose -= shift
    parts = (key, lay.time_signature, lay.doc.feel,
             f"Capo {lay.capo}" if lay.capo else "")
    return " · ".join(part for part in parts if part)
