"""chordc - a local, offline chord-sheet compiler.

A pure library:

* ``parse(text) -> Document`` (AST + warnings)
* ``layout(doc, settings, **options) -> LayoutResult`` (primitives + boxes)
* ``render_pdf(result, path)``

The CLI (``chordc.cli``) is a thin wrapper around these.
"""

from __future__ import annotations

__version__ = "0.1.0"

from .chord import Chord, ChordStyle, NNSStyle, parse_chord  # noqa: F401
from .compile import RenderOptions  # noqa: F401
from .config import Settings, load_config  # noqa: F401
from .layout import Layout, LayoutResult, layout  # noqa: F401
from .parser import Document, Warning, parse  # noqa: F401
from .testing import check_layout  # noqa: F401

__all__ = ["Chord", "ChordStyle", "NNSStyle", "parse_chord", "Settings",
           "load_config", "Document", "Warning", "parse", "layout", "Layout",
           "LayoutResult", "check_layout", "RenderOptions",
           "__version__"]
