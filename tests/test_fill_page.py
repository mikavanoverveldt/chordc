from chordc import Settings, check_layout
from chordc.compile import compile_source

SONG = """: Verse
G D Em C
- the ferry horn is calling low
G D C C
: Chorus
C D G Em
C D G G
"""


def _bars(result):
    """Top of every chord row."""
    return [row.top for row in result.rows]


def _build(source, **options):
    return compile_source(source, Settings(), **options)[1]


def test_spare_height_goes_mostly_to_sections_within_limits():
    plain, filled = _build(SONG), _build(SONG, fill_page=True)
    check_layout(filled)
    assert len(filled.pages) == 1
    moved = [b - a for a, b in zip(_bars(plain), _bars(filled))]
    pitch = 188 / 3
    assert moved[0] == 0                                  # the top stays put
    row, section = moved[1], moved[2] - moved[1]
    assert 0 < row <= 0.35 * pitch + 0.01
    assert row < section <= 0.8 * pitch + 0.01
    assert abs((moved[3] - moved[2]) - row) < 0.01


def test_text_moves_with_the_row_below_it():
    def gap(result):
        text = next(p for p in result.pages[0].prims
                    if p.text.startswith("the ferry"))
        return result.rows[1].top - text.y

    assert abs(gap(_build(SONG)) - gap(_build(SONG, fill_page=True))) < 0.01


def test_a_nearly_full_page_never_spills_and_long_charts_are_untouched():
    for rows in range(4, 40):
        source = ": A\n" + "C F G C\n- words\n" * rows
        plain, filled = _build(source), _build(source, fill_page=True)
        assert len(filled.pages) == len(plain.pages)
        check_layout(filled)
        if len(plain.pages) > 1:
            assert filled.pages == plain.pages
        assert filled.warnings == plain.warnings


def test_a_leading_page_break_does_not_move_the_top():
    source = "+\n" + SONG
    plain, filled = _build(source), _build(source, fill_page=True)
    assert _bars(filled)[0] == _bars(plain)[0]
