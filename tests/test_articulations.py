from chordc import Settings, check_layout
from chordc.layout import Layout
from chordc.parser import parse


def _layout(source):
    doc = parse(source)
    assert "unknown_mark" not in [w.code for w in doc.warnings]
    result = Layout(doc, Settings()).run()
    check_layout(result, settings=Settings())
    return result


def _marked(source):
    return [(it.raw, [m.name for m in it.marks])
            for row in parse(source).blocks for bar in row.bars
            for it in bar.items]


def test_articulation_belongs_to_the_chord_before_it_also_in_split_bars():
    assert _marked("C !stop D !accent\n") == [
        ("C", ["stop"]), ("D", ["accent"])]
    assert _marked("Dm7_!choke G7 !stacc\n") == [
        ("Dm7", ["choke"]), ("G7", ["stacc"])]
    assert len(parse("Dm7_!choke G7\n").blocks[0].bars) == 1
    # nothing before it on the line: the next chord
    assert _marked("C\n!marcato D\n") == [("C", []), ("D", ["marcato"])]


def test_each_mark_prints_over_its_own_chord_and_stacks():
    result = _layout("C !accent !stacc D !marcato E !stop F !choke\n")
    prims = result.pages[0].prims
    marks = [p for p in prims if p.meta.get("role") == "mark"]
    chords = [p for p in prims if p.meta.get("role") == "chord"]
    top = result.rows[0].top
    assert [p.kind for p in marks] == [
        "circle", "path", "path", "path", "path"]
    dot, accent = marks[0], marks[1]
    assert max(y for c in accent.points for _x, y in c) < dot.y - dot.width
    for mark, chord in zip(marks[1:], chords):
        xs = [x for c in mark.points for x, _y in c]
        ys = [y for c in mark.points for _x, y in c]
        assert chord.x - 8 < (min(xs) + max(xs)) / 2 < chord.x + 30
        assert top <= min(ys) and max(ys) < chord.y - 20


def test_marks_clear_diamonds_fermatas_and_voltas():
    _layout('= Outro\n( G 1. C diamond !choke "hold" ) 2. <D fermata '
            '!marcato !accent !stacc\nEm7_A7 !stop !accent D.C.\n')


def _accent_height(source):
    """How far the first mark stands above the first chord's baseline."""
    prims = _layout(source).pages[0].prims
    mark = next(p for p in prims if p.meta.get("role") == "mark")
    chord = next(p for p in prims if p.meta.get("role") == "chord")
    return chord.y - max(y for c in mark.points for _x, y in c)


def test_a_tall_chord_does_not_lift_the_marks_of_its_neighbours():
    assert abs(_accent_height("C !accent D diamond !choke\n")
               - _accent_height("C !accent D\n")) < 0.01
