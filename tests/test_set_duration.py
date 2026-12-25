from chordc.duration import parse_duration, song_length
from chordc.parser import parse
from chordc.web.service import EditorService


def chart(front, body="C G Am F\n"):
    return f"---\n{front}\n---\n\n{body}"


def test_formats():
    assert parse_duration("3:45") == 225
    assert parse_duration("75:00") == 4500
    assert parse_duration('"3:45"') == 225  # YAML habit
    assert parse_duration("1:02:03") == 3723
    for bad in ("", "4", "3:5", "3:75", "0:00", "1:75:00", "3m45"):
        assert parse_duration(bad) is None, bad


def test_written_beats_estimate_and_untimed_stays_untimed():
    assert song_length(parse(chart("tempo: 120\nduration: 3:45"))) == (225, False)
    # 4 bars x 4 beats at 120
    assert song_length(parse(chart("tempo: 120"))) == (8, True)
    assert song_length(parse(chart("title: x"))) == (None, False)
    assert song_length(parse(chart("tempo: 120", "- words only\n"))) == (None, False)


def test_bad_duration_warns_and_falls_back():
    doc = parse(chart("tempo: 120\nduration: soon"))
    assert [w.line for w in doc.warnings] == [3]
    assert song_length(doc) == (8, True)


def test_absurd_tempo_is_untimed_not_a_crash():
    assert song_length(parse(chart("tempo: 0." + "0" * 320 + "1"))) == (None, False)


def test_library_reports_length(tmp_path):
    (tmp_path / "a.txt").write_text(chart("duration: 2:00"), "utf-8")
    (tmp_path / "b.txt").write_text("C G\n", "utf-8")
    found = {c["path"]: (c["seconds"], c["estimated"], c["warnings"])
             for c in EditorService(tmp_path).library()["charts"]}
    assert found == {"a.txt": (120, False, 0), "b.txt": (None, False, 0)}
