from chordc.api import schema
from chordc.cli import _build_parser, _settings_from_args
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.parser import SectionTitle, parse
from chordc.rehearsal import rehearsal_letters
from chordc.testing import check_layout

ON = Settings(rehearsal_letters=True)


def letters(source):
    blocks = parse(source).blocks
    got = rehearsal_letters(blocks)
    return [got.get(id(b)) for b in blocks if isinstance(b, SectionTitle)]


def test_same_title_and_chords_reuse_the_letter():
    source = (": Verse\nC F G C\nAm F G C\n= Chorus\nF G C C\n"
              ": verse  quieter\nC F G C Am F G C\n"   # other line breaks
              ": Verse\nC F G Am\n"                    # other chords
              ": Chorus\n"                             # "play it again"
              ": Solo\nF G C C\n")                     # other title
    assert letters(source) == ["A", "B", "A", "C", "B", "D"]


def test_beat_strokes_are_part_of_the_music():
    # C held three beats is not C for one
    assert letters(": V\nC,, G\n: V\nC G,,\n") == ["A", "B"]


def test_empty_titles_and_floats_take_no_letter():
    assert letters("=\nC\n: Tag\nC\n<= coda\nD\n: Tag\nC\n") == [
        None, "A", "A"]


def test_letters_go_on_after_z():
    source = "".join(f": Part {n}\nC\n" for n in range(28))
    assert letters(source)[25:] == ["Z", "AA", "BB"]


def drawn(source, settings):
    result = compile_source(source, settings)[1]
    check_layout(result)
    return [p for page in result.pages for p in page.prims]


def test_letter_box_stands_before_the_title_in_every_column():
    source = ": Intro\nC\n=  Bridge\nD\n=     Outro\nE\n"
    prims = drawn(source, ON)
    texts = {p.text: p for p in prims if p.kind == "text"}
    boxes = sorted((p for p in prims if p.kind == "rect" and not p.fill),
                   key=lambda p: (p.y, p.x))
    assert len(boxes) == 6
    for letter, title, box in zip("ABC", boxes[1::2], boxes[::2]):
        assert box.x + box.width < title.x
        assert box.x < texts[letter].x < box.x + box.width
    # off by default: no letters, one box per title
    plain = drawn(source, Settings())
    assert not [p for p in plain
                if p.meta.get("role") == "rehearsal_letter"]


def test_cli_flag_and_editor_option():
    args = _build_parser().parse_args(["x.txt", "--rehearsal-letters"])
    assert _settings_from_args(args).rehearsal_letters
    assert "rehearsal_letters" in str(schema())
