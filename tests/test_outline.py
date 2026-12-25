"""The editor's section outline counts bars from the compile rows."""
from chordc.web.service import EditorService


def test_compile_rows_carry_their_bar_counts(tmp_path):
    source = "---\ntitle: T\n---\n= A\n(C G\nAm F) x2\n: B\nX C D %\n- words\n"
    rows = EditorService(tmp_path).compile_payload(source)["rows"]
    # X is an empty cell, not a bar; % is one.
    # A repeat group over two lines is two rows, each with its own line, both inside section A.
    # Titles and text lines are rows too (for the preview's caret mark), with no bars.
    assert [(row["line"], row["bars"]) for row in rows if "bars" in row] == [(5, 2), (6, 2), (8, 3)]
