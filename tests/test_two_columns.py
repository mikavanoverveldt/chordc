"""``columns: 2``: sections flow down two columns under one header."""

from collections import defaultdict

from chordc import Settings, api, check_layout
from chordc.cli import _build_parser, _options_from_args
from chordc.compile import compile_source

#: five 4-row sections: two pages in one column, one page in two
SONG = "---\ntitle: T\nartist: A\n{meta}---\n" + "".join(
    f": Part {n}\n" + "C G Am F\n" * 4 for n in range(1, 6))


def _compile(source, settings=Settings(), **options):
    lay, result = compile_source(source, settings, **options)
    check_layout(result, settings=settings)
    return lay, result


def _places(result, per_section=4):
    """The ``(page, column)`` set of every section's rows."""
    return [{(r.page, r.column) for r in result.rows[k:k + per_section]}
            for k in range(0, len(result.rows), per_section)]


def test_columns_save_pages_and_keep_sections_whole():
    _, one = _compile(SONG.format(meta=""))
    _, two = _compile(SONG.format(meta="columns: 2\n"))
    assert len(one.pages) == 2 and len(two.pages) == 1
    assert {r.column for r in one.rows} == {None}
    assert all(len(place) == 1 for place in _places(two))
    assert {r.column for r in two.rows} == {0, 1}
    # one full-width header; rows stay on their own side of the page
    roles = [p.meta.get("role") for p in two.pages[0].prims]
    assert roles.count("title") == roles.count("header_rule") == 1
    artist = next(p for p in two.pages[0].prims
                  if p.meta.get("role") == "artist")
    assert artist.x > two.pages[0].width - 30
    left = max(r.right for r in two.rows if r.column == 0)
    assert left < two.pages[0].width / 2 < min(
        r.left for r in two.rows if r.column == 1)


def test_float_sections_move_whole_and_plus_starts_the_next_column():
    source = "".join(f"<= {n}\n" + "C G Am F\n" * 4 for n in "ABCDE")
    _, result = _compile(source, columns=2)
    assert all(len(place) == 1 for place in _places(result))
    _, result = _compile("C\n+\nD\n+\nE\n", columns=2)
    assert [(r.page, r.column) for r in result.rows] == [
        (0, 0), (0, 1), (1, 0)]


def test_a_section_taller_than_a_column_still_flows():
    _, result = _compile(": Long\n" + "C G Am F\n" * 30, columns=2)
    used = defaultdict(int)
    for row in result.rows:
        used[row.page, row.column] += 1
    assert sum(used.values()) == 30 and len(used) >= 2
    assert used[0, 0] > 8


def test_narrow_columns_keep_long_lines_readable():
    words = "a rather long remark about how this part should feel"
    _, result = _compile(f": Verse  {words}\nC D E F G A B C\n", columns=2)
    assert len(result.rows) == 2                # eight bars: two rows of four
    assert any(p.text == words for p in result.pages[0].prims)


def test_a_wide_bars_per_row_is_capped_in_a_column():
    _, result = _compile("Cm7_Ab C Dm G C F G C\n", Settings(bars_per_row=8),
                         columns=2)
    assert [len(r.bars) for r in result.rows] == [4, 4]


def test_narrow_cells_do_not_shrink_ordinary_chords():
    _, result = _compile("G Em7 Am7 D\n", columns=2)
    sizes = [p.size for p in result.pages[0].prims
             if p.meta.get("role") == "chord"]
    assert len(sizes) == 4 and min(sizes) > 0.8 * 34


def test_option_overrides_front_matter_and_is_reported():
    source = SONG.format(meta="columns: 2\n")
    assert len(_compile(source, columns=1)[1].pages) == 2
    args = _build_parser().parse_args(["x.txt", "--columns", "2"])
    assert _options_from_args(args).columns == 2
    assert api.effective_options(source)["options"]["columns"] == {
        "value": 2, "source": "front_matter"}
    (problem,) = api.compile(source, {"columns": 3})["diagnostics"]
    assert problem["code"] == "invalid_options"
    _, result = compile_source("---\ncolumns: 3\n---\nC\n", Settings())
    assert [w.message for w in result.warnings] == ["columns must be 1 or 2"]
