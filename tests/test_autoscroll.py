from chordc.parser import parse


def test_duration_is_known_front_matter_and_prints_nothing():
    doc = parse("---\nduration: 3:45\n---\nC G\n")
    assert not doc.warnings
    assert "3:45" not in repr(doc)
