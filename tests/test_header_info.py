"""The key / time / feel / capo line under the header."""

from chordc.compile import RenderOptions, compile_source
from chordc.config import Settings
from chordc.testing import check_layout

SRC = """---
title: Porch Light
key: G
time: 4/4
feel: Shuffle
capo: 2
---
G | C | D7 | G
"""
ON = Settings(info_line=True)


def _texts(result, role):
    return [p.text for page in result.pages for p in page.prims
            if p.meta.get("role") == role]


def test_line_follows_transposition_and_replaces_the_footer_capo():
    _, result = compile_source(SRC, ON, transpose=2)
    assert _texts(result, "info_line") == ["Key A · 4/4 · Shuffle · Capo 2"]
    assert _texts(result, "footer_url") == []
    assert result.warnings == []
    assert check_layout(result)


def test_capo_shapes_keep_the_sounding_key():
    for options in (RenderOptions(capo_shapes=True),
                    RenderOptions(capo_shapes=True, key="A")):
        _, result = compile_source(SRC, ON, options)
        key = options.key or "G"
        assert _texts(result, "info_line")[0].startswith(f"Key {key} · ")


def test_off_by_default_and_absent_fields_take_no_room():
    _, off = compile_source(SRC, Settings())
    assert _texts(off, "info_line") == []
    assert _texts(off, "footer_url") == ["Capo 2"]
    plain = "G | C | D | G\n"
    _, a = compile_source(plain, Settings())
    _, b = compile_source(plain, ON)
    assert a.pages[0].prims == b.pages[0].prims


def test_every_page_has_the_line_and_stays_inside_the_page():
    body = "G | C | D7 | G\n" * 40
    _, result = compile_source(SRC + body, ON)
    assert len(result.pages) > 1
    assert len(_texts(result, "info_line")) == len(result.pages)
    assert check_layout(result)


def test_footer_keeps_the_capo_when_the_line_is_cut_off():
    src = SRC.replace("feel: Shuffle", "feel: " + "very laid back " * 20)
    _, result = compile_source(src, ON)
    assert "Capo" not in _texts(result, "info_line")[0]
    assert _texts(result, "footer_url") == ["Capo 2"]
