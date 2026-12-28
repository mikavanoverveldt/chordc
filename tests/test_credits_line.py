"""F122: the copyright / CCLI line above the footer."""
from chordc.compile import compile_source
from chordc.config import Settings
from chordc.credits import credits_text
from chordc.testing import check_layout

CHART = "---\ntitle: T\ncopyright: 2024 A. Name\n{extra}---\n{body}"
BODY = "C F G C\n"


def _credits(result):
    return [(n, p) for n, page in enumerate(result.pages)
            for p in page.prims if p.meta.get("role") == "credits"]


def _run(extra="", body=BODY, **settings):
    return compile_source(CHART.format(extra=extra, body=body),
                          Settings(**settings))[1]


def test_text():
    assert credits_text("2024 A. Name", "1234567", False) == \
        "\u00a9 2024 A. Name \u00b7 CCLI Song # 1234567"
    assert credits_text('"(C) A. Name"', "", True) == "\u00a9 A. Name"
    # as the editor saves a value holding quotes and " #"
    assert credits_text(r'"The \"Tin\" Kettles #2"', "", True) == 'The "Tin" Kettles #2'
    assert credits_text("Public Domain", "Licence 55", False) == \
        "Public Domain \u00b7 CCLI Licence 55"
    assert credits_text("2024 A. Name", "", False) == ""
    assert credits_text("", "", True) == ""


def test_copyright_alone_changes_nothing_unless_asked():
    plain = compile_source("---\ntitle: T\n# note\n---\n" + BODY * 40,
                           Settings())[1]
    noted = _run(body=BODY * 40)
    assert [p.prims for p in noted.pages] == [p.prims for p in plain.pages]
    assert len(_credits(_run(show_copyright=True))) == 1


def test_first_page_only_clear_of_chart_and_footer():
    result = _run("ccli: 77\n", "C F G C\n- words\n" * 40)
    assert len(result.pages) > 1
    [(page, line)] = _credits(result)
    assert page == 0
    assert check_layout(result)
    footer = [p for p in result.pages[0].prims
              if str(p.meta.get("role")).startswith("footer_")]
    assert footer and all(line.y <= p.y - 10 for p in footer)
    lowest = max(p.y for p in result.pages[0].prims
                 if "row" in p.meta and p.kind == "text")
    assert lowest < line.y - line.size


def test_footer_off_hides_it():
    assert not _credits(_run("ccli: 77\n", footer=False))
