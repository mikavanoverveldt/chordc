"""Layout a chart carries in its front matter, so it looks the same everywhere."""

from __future__ import annotations

from .config import FONT_SIZES, PAPER
from .fonts import CHORD_FONTS, TEXT_FONTS

_CHOICES = {
    "paper": tuple(PAPER),
    "orientation": ("portrait", "landscape"),
    "font_size": tuple(FONT_SIZES),
    "bars_per_row": tuple(range(1, 17)),
    "align": ("left", "center", "right"),
    "chord_font": CHORD_FONTS,
    "text_font": TEXT_FONTS,
    "section_style": ("regular", "bold", "italic"),
}

#: front-matter keys, named like the settings they set
LAYOUT_KEYS = tuple(_CHOICES)


def read_layout(meta: dict) -> tuple[dict, list[tuple[str, str]]]:
    """``(settings values, [(key, problem)])`` from front-matter ``meta``."""
    values, problems = {}, []
    for key, choices in _CHOICES.items():
        typed = meta.get(key, "")
        if not typed:
            continue
        match = next((c for c in choices
                      if str(c).casefold() == typed.casefold()), None)
        if match is None:
            expected = ("1 to 16" if key == "bars_per_row"
                        else ", ".join(choices))
            problems.append((key, f"invalid layout value {typed!r} for {key}"
                                  f" (expected {expected})"))
        else:
            values[key] = match
    return values, problems
