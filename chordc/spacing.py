"""Vertical rhythm: the single source of truth for page and block spacing.

Every vertical measurement used by :mod:`chordc.layout` lives here.  Keeping
the numbers in one module makes the page-flow estimates and the drawing code
share exactly the same rhythm, and gives ``check_layout`` a stable definition
of a row's vertical extent.
"""

from __future__ import annotations

#: per font-size preset vertical metrics (A4 portrait, measured at M).
#: ``row`` is the default chord-row pitch, ``sect`` a title's advance and
#: ``lead`` the extra room before a chord row that follows a title or text
METRICS = {
    "XL": dict(content_top=58.0, row=85.0, row_off=45.0, sect=38.5,
               sect_box_top=10.0, lead=5.8, text=30.5, text_off=30.4,
               blank=19.5, gap=15.0, tab_pitch=9.0, tab_pad=5.0,
               tab_after=25.0, ruler=23.0),
    "L": dict(content_top=54.0, row=74.0, row_off=39.0, sect=33.0,
              sect_box_top=10.0, lead=5.0, text=26.0, text_off=26.0,
              blank=17.0, gap=13.0, tab_pitch=8.0, tab_pad=4.5,
              tab_after=22.0, ruler=20.0),
    "M": dict(content_top=50.0, row=188 / 3, row_off=33.25, sect=27.75,
              sect_box_top=10.0, lead=4.3, text=21.75, text_off=21.7,
              blank=14.0, gap=11.0, tab_pitch=7.0, tab_pad=4.0,
              tab_after=19.0, ruler=17.0),
    "S": dict(content_top=50.0, row=54.0, row_off=29.0, sect=25.7,
              sect_box_top=10.0, lead=3.7, text=19.0, text_off=19.5,
              blank=12.0, gap=9.5, tab_pitch=6.5, tab_pad=3.5,
              tab_after=16.5, ruler=15.0),
    "XS": dict(content_top=50.0, row=46.0, row_off=25.0, sect=23.6,
               sect_box_top=10.0, lead=3.0, text=16.0, text_off=17.0,
               blank=10.0, gap=8.0, tab_pitch=6.0, tab_pad=3.0,
               tab_after=13.5, ruler=13.0),
}

#: a chart too long for its pages tightens only the row pitch, in steps of
#: chordsheet.com's millimetres (22 by default, 14 at the least)
ROW_STEP = 188 / 66
ROW_MIN = 14 * ROW_STEP          # at M; scales with the chord size

#: room a mark takes above the bar lines, at M: ``(extra row height after a
#: row, extra after a title or text, ink height above the bar top)``
LANES = {
    "push": (34.0, 16.0, 35.0),
    "volta": (25.0, 7.0, 25.0),
    "repeat": (18.5, 0.0, 13.0),
    "annotation": (14.0, 0.0, 18.0),
    "fermata": (14.0, 14.0, 22.0),
    "diamond": (0.0, 0.0, 15.5),
    "sign": (0.0, 2.0, 23.0),        # segno / coda
    "fine": (10.0, 0.0, 12.0),
    "nav_text": (0.0, 0.0, 12.0),    # D.C. / D.S.
}

#: line-height factor for wrapped text and annotations
LINE_H = 1.18

#: keep every primitive inside this inset from the page edge
PAGE_INSET = 3.0

#: chord rows may reach this close to the page bottom, text lines this close
BOTTOM_MARGIN = 22.0
TEXT_BOTTOM_MARGIN = 62.0


def metrics(font_size: str) -> dict:
    """Vertical metrics for a font-size preset (unknown -> ``M``)."""
    return dict(METRICS.get(font_size, METRICS["M"]))


def tab_height(m: dict, lines: int) -> float:
    """A TAB*n* block: fixed line pitch, so it grows with ``lines``.

    No lines is a lone ``X``: empty space of one chord-row pitch.
    """
    if not lines:
        return m["row"]
    return (lines - 1) * m["tab_pitch"] + m["tab_after"]
