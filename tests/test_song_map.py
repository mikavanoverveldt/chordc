import pytest

from chordc.compile import compile_source
from chordc.config import Settings
from chordc.testing import check_layout


def _compile(body, value="auto", **settings):
    head = f"---\ntitle: T\nmap: {value}\n---\n" if value else ""
    return compile_source(head + body, Settings().merged(settings))[1]


def _texts(result, role="map"):
    return [p.text for p in result.pages[0].prims if p.meta.get("role") == role]


SONG = (": Intro\nC F G C\n: Verse\n(C F G C) x2\n: Chorus\nF G C C\n"
        ": Chorus\nF G C C\n= Bridge\nAm F C G 1. F G 2. G G\n"
        "<= Outro\nC %1\n: Chorus x2\n")


def test_auto_counts_bars_and_merges():
    result = _compile(SONG)
    assert _texts(result) == ["Intro 4", "Verse 4 x2", "Chorus 4 x2",
                              "Bridge 12", "Outro 2", "Chorus x2"]
    assert not result.warnings
    assert check_layout(result)


@pytest.mark.parametrize("body, shown", [
    ("A (B C) D", "V 6"),                   # partial repeat: bars played
    ("(A B) x3 C", "V 7"),
    ("(A B 1. C) 2. D", "V 6"),
    ("(A B 1.-3. C 4. D)", "V 12"),
    ("(A B\nC D) 4x", "V 4 x4"),
])
def test_repeats_and_endings(body, shown):
    assert _texts(_compile(f": V\n{body}\n")) == [shown]


def test_a_name_ending_in_x_and_a_number_is_not_a_repeat():
    assert _texts(_compile(": Sax2\nC\n: Vox2 x3\nC\n")) == [
        "Sax2 1", "Vox2 1 x3"]
    assert _texts(_compile(": V\nC\n", "[V, Vx2]")) == ["V", "V x2"]


def test_own_order_draws_chips_and_warns_about_strangers():
    song = ": Intro\nC\n: Verse 1\nC\n: Pre-Chorus\nC\n: Chorus\nC\n"
    result = _compile(song, "I V1 PC chor Cx2 Solo V2")
    assert _texts(result) == ["I", "V1", "PC", "chor", "C x2", "Solo", "V2"]
    assert len(_texts(result, "map_box")) == 7
    assert [(w.line, w.message) for w in result.warnings] == [
        (3, "map: 'Solo' matches no section title"),
        (3, "map: 'V2' matches no section title")]


def test_long_maps_wrap_above_the_chart():
    order = ", ".join(["Verse 1", "Chorus"] * 30)
    for value in (order, "auto"):
        body = "".join(f": Part {k}\nC\n" for k in range(40))
        result = _compile(": Verse 1\nC\n: Chorus\nC\n" + body, value,
                          font_size="XS")
        prims = result.pages[0].prims
        lines = {p.y for p in prims if p.meta.get("role") == "map"}
        first = min(p.y for p in prims if p.meta.get("role") == "section")
        assert len(lines) > 1 and max(lines) < first
        assert check_layout(result)


def test_without_the_field_nothing_changes():
    plain = compile_source("---\ntitle: T\n---\n" + SONG,
                           Settings())[1].pages[0].prims
    empty = _compile(SONG, '""').pages[0].prims
    assert [(p.kind, p.text, p.y) for p in plain] == [
        (p.kind, p.text, p.y) for p in empty]
