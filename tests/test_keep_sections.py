from chordc.compile import compile_source
from chordc.config import Settings

ON = Settings(keep_sections=True)


def pages(source, settings=ON):
    """The text of each page of ``source``."""
    _lay, result = compile_source(source, settings)
    return [[p.text for p in page.prims if p.kind == "text"]
            for page in result.pages]


def section(name, rows):
    return f"= {name}\n" + "C F G C\n" * rows


def page_of(sheets, text):
    return [n for n, sheet in enumerate(sheets) if text in sheet]


def rows_per_page(source, settings=ON):
    _lay, result = compile_source(source, settings)
    counts = [0] * len(result.pages)
    for row in result.rows:
        counts[row.page] += 1
    return counts


def test_section_that_would_split_starts_on_the_next_page():
    source = section("Verse", 8) + section("Chorus", 9) + section("Outro", 8)
    assert rows_per_page(source, Settings())[0] == 11     # split by default
    assert rows_per_page(source) == [8, 9, 8]
    assert page_of(pages(source), "Chorus") == [1]


def test_sections_that_fit_are_left_alone():
    source = section("Verse", 4) + section("Chorus", 4) + section("Solo", 20)
    short = section("Verse", 4) + section("Chorus", 4)
    assert compile_source(short, ON)[1].pages \
        == compile_source(short, Settings())[1].pages
    assert len(rows_per_page(source)) > 1


def test_longer_than_a_page_splits_but_keeps_the_title_with_its_repeat():
    # the opening repeat would jump to page 2 and leave "Jam" behind
    source = (section("Verse", 8) + "= Jam\n(C F G C\n" + "C F G C\n" * 4
              + "C F G C)\n" + "C F G C\n" * 20)
    sheets = pages(source)
    assert page_of(sheets, "Jam") == [1]
    assert rows_per_page(source)[0] == 8


def test_boxed_float_is_a_section_and_text_counts():
    source = ("C F G C\n" * 8 + "<= Bridge\n" + "C F G C\n" * 9
              + "<= End\n" + "C F G C\n" * 8)
    assert rows_per_page(source) == [8, 9, 8]


def test_note_between_title_and_boxed_float_does_not_strand_the_title():
    source = (section("Verse", 8) + "= Chorus\nhalf time\n<= Hook\n"
              + "C F G C\n" * 9
              + section("Outro", 8))
    sheets = pages(source)
    assert page_of(sheets, "Chorus") == page_of(sheets, "Hook") == [1]


def test_tighter_row_pitch_is_preferred_over_moving():
    source = section("Verse", 6) + section("Chorus", 6)
    assert len(pages(source)) == 1


def test_cli_flag():
    from chordc.cli import _build_parser, _settings_from_args
    args = _build_parser().parse_args(["song.txt", "--keep-sections"])
    assert _settings_from_args(args).keep_sections is True
