"""Contract tests for ``chordc.api`` (Tier 1)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from chordc import Settings
from chordc import api
from chordc.parser import parse
from chordc.cli import (_build_lint_parser, _build_parser,
                        _build_serve_parser, _build_transpose_parser,
                        _build_watch_parser)

ROOT = Path(__file__).resolve().parents[1]


def test_tokens_mark_inline_strokes_dotted_rests_and_glued_indents():
    spans = [(s["type"], s["text"])
             for s in api.tokens("A,B, XBC r2._D")["spans"]]
    assert ("symbol", ",") in spans and ("rest", "r2.") in spans
    assert ("unknown", "X") in spans and ("chord", "C") in spans


def _all_cli_flags() -> set[str]:
    parsers = [_build_parser(), _build_lint_parser(),
               _build_transpose_parser(), _build_watch_parser(),
               _build_serve_parser()]
    flags: set[str] = set()
    for parser in parsers:
        for action in parser._actions:
            if isinstance(action, argparse._HelpAction):
                continue
            flags.update(action.option_strings)
    return flags


def test_schema_covers_every_cli_flag():
    described = set()
    for entry in api.schema()["options"]:
        described.update(entry["cli"])
    missing = _all_cli_flags() - described
    assert not missing, f"CLI flags without a schema entry: {sorted(missing)}"


def test_schema_shape_and_groups():
    data = api.schema()
    assert data["api_version"] == api.api_version == 1
    assert data["groups"] == ["Page", "Chords", "Transposition",
                              "Nashville", "Diagrams", "Text", "Output"]
    required = {"name", "label", "group", "type", "enum", "min", "max",
                "default", "help", "cli", "target"}
    names = set()
    for entry in data["options"]:
        assert required <= set(entry), entry
        assert entry["group"] in data["groups"]
        assert entry["type"] in ("boolean", "integer", "number", "text",
                                 "enum", "path", "list")
        names.add(entry["name"])
    for name in ("transpose", "key", "source_key", "nns", "title", "artist",
                 "kicker", "url", "date", "show_diagrams", "one_page",
                 "spelling", "capo_shapes", "lyrics", "paper", "font_size"):
        assert name in names


def test_schema_is_json_serialisable():
    json.dumps(api.schema())


def test_effective_options_reports_default_front_matter_and_override():
    text = ("---\ntitle: File title\nartist: File artist\n"
            "kicker: First single\nkey: G\n"
            "date: 2024-01-02\n---\nC G\n")
    report = api.effective_options(text, {"transpose": 2,
                                          "font_size": "S"})
    options = report["options"]
    assert options["transpose"] == {"value": 2, "source": "override"}
    assert options["font_size"] == {"value": "S", "source": "override"}
    assert options["title"]["value"] == "File title"
    assert options["title"]["source"] == "front_matter"
    assert options["artist"]["source"] == "front_matter"
    assert options["kicker"] == {"value": "First single",
                                 "source": "front_matter"}
    assert options["key"]["source"] == "front_matter"
    assert options["date"]["value"] == "2024-01-02"
    assert options["paper"] == {"value": "a4", "source": "default"}
    assert options["bars_per_row"] == {"value": 4, "source": "default"}


def test_structured_diagnostics_have_code_range_and_fix():
    from chordc.parser import parse
    warning = parse("C G\nRULEER").warnings[0]
    assert warning.severity == "warning"
    assert warning.code == "unknown_token"
    assert (warning.line, warning.col) == (2, 1)
    assert (warning.end_line, warning.end_col) == (2, 7)
    assert warning.fix == {
        "range": {"line": 2, "col": 1, "end_line": 2, "end_col": 7},
        "replacement": "RULER",
    }
    line, column, message = warning          # historical tuple access
    assert (line, column) == (2, 1)
    assert "RULEER" in message or "RULER" in message
    assert warning[0] == 2 and warning[1] == 1


def test_diagnostics_serialise_ranges_and_stable_codes():
    from chordc.compile import compile_source
    _lay, result = compile_source(
        "---\nbogus: x\n---\nC G\nxyz\n", Settings())
    payload = api.diagnostics(result)
    codes = {item["code"] for item in payload}
    assert "unknown_front_matter" in codes
    assert "unknown_token" in codes
    for item in payload:
        assert item["severity"] == "warning"
        assert item["code"]
        assert item["range"]["line"] == item["line"]
        assert item["range"]["col"] == item["column"]
        assert item["end_line"] >= item["line"]
        assert item["end_col"] >= item["col"]
    json.dumps(payload)


def _spans(source: str, kind: str | None = None):
    spans = api.tokens(source)["spans"]
    return [s for s in spans if kind is None or s["type"] == kind]


def test_tokens_classify_the_whole_source():
    source = ("---\ntitle: Song\n---\n"
              "# comment\n: Verse\nDm7_G7 C/G (A B) x3\n"
              "- left  middle  right\n; literal  spaces\n"
              "$ C G\nD.C. al coda\nC G # trailing\n")
    spans = api.tokens(source)["spans"]
    assert spans == sorted(spans, key=lambda s: s["offset"])
    kinds = {s["type"] for s in spans}
    assert {"front_matter_key", "front_matter_value", "comment",
            "section_title", "chord", "chord_root", "chord_quality",
            "bass", "split_glue", "repeat_paren", "repeat_count", "nav",
            "text_line", "literal_line", "column_gap"} <= kinds
    root = [s for s in spans if s["type"] == "chord_root"][0]
    assert root["text"] == "D" and (root["line"], root["col"]) == (6, 1)
    glue = [s for s in spans if s["type"] == "split_glue"][0]
    assert glue["text"] == "_"
    gap = [s for s in spans if s["type"] == "column_gap"][0]
    assert gap["text"] == "  "


def test_tokens_leave_no_valid_syntax_unclassified():
    # everything the parser accepts without a warning gets a colour;
    # only text the parser drops stays "unknown"
    source = ("4:4 P1 C <G r4 C_r2 % G %% || [Am F] (C G)x3\n"
              "C. G^ Am,, N.C. <>D fermata p2 #ff0000 E TAB2 F\n")
    assert not parse(source).warnings
    spans = api.tokens(source)["spans"]
    assert [s["text"] for s in spans if s["type"] == "unknown"] == []
    types = {s["text"]: s["type"] for s in spans
             if s["type"] not in ("chord_root", "chord_quality", "bass")}
    assert types["%"] == types["%%"] == types["||"] == "symbol"
    assert types["<"] == types["<>"] == types["4:4"] == "marker"
    assert types["r4"] == types["r2"] == "rest"
    assert types["P1"] == types["#ff0000"] == "colour"
    assert types["."] == "diagram" and types["TAB2"] == "tab"
    assert _spans("xfoo C", "unknown")[0]["text"] == "xfoo"


def test_tokens_classify_style_prefixes_blocks_and_floats():
    source = "bu- Bold\nX\n<b=First A\n>:Half\nG\n<<<\nfree  text\n>>>\n"
    spans = api.tokens(source)["spans"]
    assert [s["text"] for s in spans if s["type"] == "unknown"] == []
    types = {s["text"]: s["type"] for s in spans}
    assert types["- Bold"] == "text_line"
    assert types["X"] == types["free  text"] == "literal_line"
    assert types["<b=First A"] == types[">:Half"] == "section_title"


def test_tokens_never_raise_and_reuse_the_real_parser():
    for source in ("", "\x00\ufeff\r\n", "(((([[[[", "D.C. al coda",
                   "C G Am F\n" * 100, "\U0001F600 xyz"):
        payload = api.tokens(source)
        assert payload["api_version"] == 1
        assert isinstance(payload["spans"], list)
        for span in payload["spans"]:
            assert span["type"] in api._TOKEN_TYPES
            assert span["col"] >= 1 and span["col_end"] >= span["col"]
    nav = _spans("D.C. al coda", "nav")
    assert nav and nav[0]["text"] == "D.C. al coda"
    # the tokenizer agrees with the parser about what is a chord
    assert _spans("F#m7b5/Bb", "chord")[0]["text"] == "F#m7b5/Bb"
    assert not _spans("xyz", "chord")


def _layout(source: str):
    from chordc import layout, parse
    return layout(parse(source), Settings())


def test_layout_source_map_covers_rows_bars_and_primitives():
    data = api.layout_json(_layout("C G | Am F | C\n"))
    row = data["rows"][0]
    assert row["src"] == {"line": 1, "col_start": 1, "col_end": 15}
    assert [bar["src"]["col_start"] for bar in row["bars"]] == [1, 3, 7, 10, 14]
    assert all(bar["src"]["line"] == 1 for bar in row["bars"])
    assert all({"x0", "x1", "src"} <= set(bar) for bar in row["bars"])
    chords = [p for p in data["pages"][0]["primitives"]
              if p["meta"].get("role") == "chord"]
    assert [p["src"] for p in chords] == [
        {"line": 1, "col_start": 1, "col_end": 2},
        {"line": 1, "col_start": 3, "col_end": 4},
        {"line": 1, "col_start": 7, "col_end": 9},
        {"line": 1, "col_start": 10, "col_end": 11},
        {"line": 1, "col_start": 14, "col_end": 15},
    ]
    # every primitive carries a source span, even chrome
    for page in data["pages"]:
        assert all("src" in p for p in page["primitives"])
    assert data["pages"][0]["rows"] == [{
        "row": 0, "top": row["top"], "bottom": row["bottom"],
        "left": row["left"], "right": row["right"], "src": row["src"],
    }]


def test_layout_source_map_tracks_annotations_and_modifiers():
    data = api.layout_json(_layout('C"lift" G fermata Am <> F#m7\n'))
    chords = [p for p in data["pages"][0]["primitives"]
              if p["meta"].get("role") == "chord"]
    assert chords[0]["src"] == {"line": 1, "col_start": 1, "col_end": 8}
    annotations = [p for p in data["pages"][0]["primitives"]
                   if p["meta"].get("role") == "annotation"]
    assert annotations[0]["src"] == chords[0]["src"]
    assert chords[1]["src"] == {"line": 1, "col_start": 9, "col_end": 18}
    assert chords[2]["src"] == {"line": 1, "col_start": 19, "col_end": 24}
    assert chords[3]["src"] == {"line": 1, "col_start": 25, "col_end": 29}


def test_layout_source_map_survives_multiword_nav_phrases():
    data = api.layout_json(_layout("D.C. al coda C G\n"))
    chords = [p for p in data["pages"][0]["primitives"]
              if p["meta"].get("role") == "chord"]
    assert [p["src"]["col_start"] for p in chords] == [14, 16]
    assert [p["src"]["col_end"] for p in chords] == [15, 17]


def test_layout_source_map_empty_and_title_only_documents():
    for source in ("", "---\ntitle: Only a title\n---\n", "# comment\n"):
        data = api.layout_json(_layout(source))
        assert data["rows"] == []
        assert api.locate(data, 0, 100.0, 100.0) is None
        assert api.rows_for_line(data, 1) == []
        assert all("src" in p for page in data["pages"]
                   for p in page["primitives"])
        json.dumps(data)


def test_rows_for_line_and_locate_accept_layout_and_json():
    result = _layout("C G\nAm F\n")
    data = api.layout_json(result)
    assert api.rows_for_line(result, 1) == api.rows_for_line(data, 1)
    assert len(api.rows_for_line(result, 1)) == 1
    assert api.rows_for_line(result, 2)[0]["src"]["line"] == 2
    assert api.rows_for_line(result, 99) == []
    row = data["rows"][0]
    x = (row["left"] + row["right"]) / 2.0
    y = (row["top"] + row["bottom"]) / 2.0
    assert api.locate(result, 0, x, y) == api.locate(data, 0, x, y)
    assert api.locate(result, 0, x, y)["index"] == 0
    assert api.locate(result, 0, -100.0, y) is None
    assert api.locate(result, 9, x, y) is None
    assert api.locate(result, 0, "not-a-number", y) is None


def test_chord_info_reports_every_field():
    data = api.chord_info("Dm7b5/G", key="C")
    assert data["ok"] is True
    assert data["input"] == "Dm7b5/G"
    assert (data["root"], data["root_pc"]) == ("D", 2)
    assert (data["bass"], data["bass_pc"]) == ("G", 7)
    assert data["quality"] == "hdim"
    assert data["suffix"] == "m7b5"
    assert data["text"] == "Dm7b5/G"
    assert data["nns"] == "2\u00f87/5"
    assert data["parts"] == [["D", "root"], ["m", "word"], ["7", "raised"],
                             ["♭5", "raised"], ["/", "root"],
                             ["G", "root"]]
    assert data["optional"] is False
    assert data["blank"] is False and data["nc"] is False
    assert api.chord_info("Cmaj7", style={"maj7_style": "triangle"}
                          )["text"] == "C\u25b3"
    blank = api.chord_info("*")
    assert blank["blank"] is True and blank["root"] is None
    assert api.chord_info("N.C.")["nc"] is True
    assert api.chord_info("not-a-chord")["ok"] is False
    with pytest.raises(ValueError):
        api.chord_info(None)


def test_diatonic_chords_major_minor_and_spelling():
    major = api.diatonic_chords("C")
    assert major["mode"] == "major"
    assert [c["root"] for c in major["chords"]] == list("CDEFGAB")
    assert [c["triad"] for c in major["chords"]] == [
        "C", "Dm", "Em", "F", "G", "Am", "Bdim"]
    assert [c["seventh"] for c in major["chords"]] == [
        "Cmaj7", "Dm7", "Em7", "Fmaj7", "G7", "Am7", "Bm7b5"]
    assert [c["roman"] for c in major["chords"]] == [
        "I", "ii", "iii", "IV", "V", "vi", "vii"]
    assert major["chords"][0]["nns"] == "1"
    minor = api.diatonic_chords("Am")
    assert minor["mode"] == "minor"
    assert [c["root"] for c in minor["chords"]] == list("ABCDEFG")
    assert [c["quality"] for c in minor["chords"]] == [
        "min", "dim", "maj", "min", "min", "maj", "maj"]
    assert minor["chords"][0]["roman"] == "i"
    assert minor["chords"][2]["roman"] == "III"
    flats = api.diatonic_chords("Bb")
    assert [c["root"] for c in flats["chords"]] == [
        "Bb", "C", "D", "Eb", "F", "G", "A"]
    assert api.diatonic_chords("Q")["ok"] is False
    with pytest.raises(ValueError):
        api.diatonic_chords(3)


def test_transpose_preview_lists_changed_chords():
    source = "---\nkey: C\n---\nC G Am F # keep\n"
    data = api.transpose_preview(source, key="D")
    assert data["ok"] is True
    assert data["by"] == 2
    assert data["source_key"] == "C" and data["target_key"] == "D"
    assert data["text"] == "---\nkey: D\n---\nD A Bm G # keep\n"
    assert data["source"] == source
    assert [(c["line"], c["col"], c["from"], c["to"])
            for c in data["chords"]] == [
        (4, 1, "C", "D"), (4, 3, "G", "A"),
        (4, 5, "Am", "Bm"), (4, 8, "F", "G")]
    down = api.transpose_preview(source, by=-2)
    assert down["target_key"] == "Bb"
    assert down["chords"][0]["to"] == "Bb"
    assert api.transpose_preview("C G", key="nope")["ok"] is False
    with pytest.raises(ValueError):
        api.transpose_preview(None, by=2)


def test_diagram_reports_frets_positions_and_missing_shapes():
    data = api.diagram("C")
    assert data["ok"] is True
    assert data["dictionary"] == "guitar"
    assert data["strings"] == 6
    assert data["frets"] == [None, 3, 2, 0, 1, 0]
    assert data["frets_text"] == "x32010"
    assert data["base_fret"] == 1 and data["rows"] == 3
    assert data["positions"][0] == {"string": 1, "fret": None,
                                    "finger": None}
    assert data["positions"][1]["fret"] == 3
    missing = api.diagram("not-a-chord")
    assert missing["ok"] is False
    assert missing["dictionary"] == "guitar"
    assert api.diagram("C", "none")["ok"] is False
    with pytest.raises(ValueError):
        api.diagram(2)


def test_effective_options_reports_config_values(tmp_path: Path):
    pytest.importorskip("yaml")
    config = tmp_path / "chordc.yaml"
    config.write_text("paper: letter\nfont_size: XS\n", "utf-8")
    report = api.effective_options("C", {"config": str(config)})
    assert report["options"]["paper"] == {"value": "letter",
                                          "source": "config"}
    assert report["options"]["font_size"] == {"value": "XS",
                                              "source": "config"}
    # an explicit override beats the config file
    report = api.effective_options(
        "C", {"config": str(config), "paper": "a4"})
    assert report["options"]["paper"] == {"value": "a4",
                                          "source": "override"}


# --------------------------------------------------------------------------
# Compilation facade
# --------------------------------------------------------------------------


def test_compile_returns_pdf_layout_diagnostics_and_metadata():
    import base64
    source = "---\ntitle: Song\nartist: Me\nkey: G\n---\nC G\nAm F\n"
    data = api.compile(source, {"transpose": 2, "font_size": "S"})
    assert data["api_version"] == api.api_version
    assert isinstance(data["pdf_bytes"], bytes)
    assert data["pdf_bytes"].startswith(b"%PDF-")
    assert base64.b64decode(data["pdf_base64"]) == data["pdf_bytes"]
    assert data["layout"]["rows"], data["layout"]
    assert data["layout"]["pages"][0]["primitives"]
    assert data["layout"]["page_size"]["width"] > 0
    assert data["metadata"]["title"] == "Song"
    assert data["metadata"]["artist"] == "Me"
    assert data["metadata"]["key"] == "G"
    assert data["diagnostics"] == []
    options = data["effective_options"]["options"]
    assert options["transpose"] == {"value": 2, "source": "override"}
    assert options["font_size"] == {"value": "S", "source": "override"}
    assert options["title"] == {"value": "Song", "source": "front_matter"}
    json.dumps({k: v for k, v in data.items() if k != "pdf_bytes"})


def test_compile_is_deterministic_and_accepts_garbage():
    source = "C G\nAm F\n"
    first = api.compile(source)
    second = api.compile(source)
    assert first["pdf_bytes"] == second["pdf_bytes"]
    assert first["layout"] == second["layout"]
    # non-string input and odd options never take the caller down
    for bad in (None, 42, b"C G"):
        data = api.compile(bad)
        assert isinstance(data["pdf_bytes"], bytes)
    for options in ("nope", [], {"transpose": "two"},
                    {"transpose": 999}, {"settings": "nope"}):
        data = api.compile("C G", options)
        assert data["api_version"] == api.api_version
        assert isinstance(data["pdf_bytes"], bytes)
    broken = api.compile("C G", {"transpose": "two"})
    assert broken["pdf_bytes"] == b""
    assert broken["pdf_base64"] == ""
    assert broken["diagnostics"][0]["severity"] == "error"
    assert broken["diagnostics"][0]["code"] == "invalid_options"
    assert broken["layout"]["rows"] == []
    json.dumps(broken["diagnostics"])


def test_compile_book_labels_files_and_pages():
    data = api.compile_book([
        {"source": "---\ntitle: One\n---\nC G\n", "label": "one.txt"},
        {"source": "A D\n", "label": "two.txt"},
    ])
    assert isinstance(data["pdf_bytes"], bytes) and data["pdf_bytes"]
    assert len(data["layout"]["pages"]) == 2
    assert [row["page"] for row in data["layout"]["rows"]] == [0, 1]
    assert data["metadata"]["title"] == "One"
    # a failing item becomes an error diagnostic, the rest still compiles
    data = api.compile_book([{"source": "C", "label": "ok.txt"},
                             {"label": "missing.txt", "source": None},
                             17])
    codes = [d["code"] for d in data["diagnostics"]]
    assert "file_error" in codes
    assert data["pdf_bytes"]
    files = {d.get("file") for d in data["diagnostics"]}
    assert "missing.txt" in files
    # nothing compilable at all still returns the contract shape
    empty = api.compile_book([])
    assert empty["pdf_bytes"] == b"" and empty["diagnostics"]
    assert set(empty) == set(api.compile(""))
    assert empty["layout"]["rows"] == []
    assert empty["layout"]["api_version"] == api.api_version
    with_bad_options = api.compile_book(["C"], {"transpose": "x"})
    assert with_bad_options["diagnostics"][0]["code"] == "invalid_options"


def test_lint_reports_files_and_read_errors(tmp_path: Path):
    good = tmp_path / "good.txt"
    good.write_text("C G\n", "utf-8")
    bad = tmp_path / "bad.txt"
    bad.write_text("C G\nZZZ\n", "utf-8")
    data = api.lint([str(good), str(bad), str(tmp_path / "gone.txt")])
    assert data["api_version"] == api.api_version
    assert data["ok"] is False
    assert [item["path"] for item in data["files"]] == [
        str(good), str(bad), str(tmp_path / "gone.txt")]
    assert data["files"][0]["warning_count"] == 0
    assert data["files"][0]["diagnostics"] == []
    assert data["files"][1]["diagnostics"][0]["code"] == "unknown_token"
    assert data["files"][1]["diagnostics"][0]["file"] == str(bad)
    assert data["files"][2]["diagnostics"][0]["code"] == "file_error"
    assert data["files"][2]["diagnostics"][0]["severity"] == "error"
    assert len(data["diagnostics"]) == 2
    # in-memory text works too, and a clean run is ok
    clean = api.lint([{"path": "x.txt", "text": "C G\n"}])
    assert clean["ok"] is True and clean["files"][0]["warning_count"] == 0
    assert api.lint("nope")["ok"] is False
    json.dumps(data)


def test_transpose_source_facade_round_trips():
    source = "---\nkey: C\n---\nC [G] Am F\n"
    up = api.transpose_source(source, 2)
    assert "key: D" in up and "D [A] Bm G" in up
    assert api.transpose_source(up, -2) == source
    assert api.transpose_source("C G", key="D") == "C G"
    assert api.transpose_source("C G", key="D", source_key="C") == "D A"
    with pytest.raises(ValueError):
        api.transpose_source(None)
    with pytest.raises(ValueError):
        api.transpose_source("C", "x")
    with pytest.raises(ValueError):
        api.transpose_source("C", 2, key=3)


def test_lyrics_preview_block_tree():
    markdown = ("# Chorus\n\nSing **loud** and *soft*\n\n"
                "> quote\n\n---\n\n::: break\n")
    data = api.lyrics_preview(markdown)
    assert data["api_version"] == api.api_version
    kinds = [block["kind"] for block in data["blocks"]]
    assert kinds[0] == "heading"
    assert "para" in kinds and "quote" in kinds and "rule" in kinds
    heading = data["blocks"][0]
    assert heading["level"] == 1 and heading["line"] == 1
    assert heading["spans"] == [{"text": "Chorus", "style": "bold"}]
    para = next(b for b in data["blocks"] if b["kind"] == "para")
    styles = {span["style"] for span in para["spans"]}
    assert {"regular", "bold", "italic"} <= styles
    assert api.lyrics_preview(None)["blocks"] == []
    json.dumps(data)


def test_chord_info_accepts_options_object_and_includes_diagram():
    data = api.chord_info("C", {"key": "G", "diagram_dict": "guitar",
                                "maj7_style": "triangle"})
    assert data["ok"] is True
    assert data["nns"] == "4"
    assert data["diagram"]["ok"] is True
    assert data["diagram"]["frets_text"] == "x32010"
    assert api.chord_info("Cmaj7", {"maj7_style": "triangle"})["text"] == \
        "C\u25b3"
    off = api.chord_info("C", {"show_diagrams": False})
    assert off["diagram"] is None
    none = api.chord_info("C", {"diagram_dict": "none"})
    assert none["diagram"] is None
    # unknown shapes keep the chord data and simply omit the diagram
    assert api.chord_info("Dm7b5/G")["diagram"] is None


@pytest.mark.parametrize("key, options, shown", [
    ("Bb", {"transpose": 1}, "B"),
    ("A", {"transpose": 1}, "A#"),
    ("F#m", {"transpose": 1}, "Gm"),
    ("Ebm", {"transpose": -2}, "Dbm"),
    ("C", {"key": "Db", "transpose": 2}, "Eb"),
    ("Bb", {"transpose": 3, "capo_shapes": True}, "B"),
    ("A", {"transpose": 1, "spelling": "flats"}, "Bb"),
])
def test_sheet_key_is_spelled_like_the_chords(key, options, shown):
    source = f"---\nkey: {key}\ncapo: 2\n---\n: V\n{key}\n"
    result = api.compile(source, options)
    assert result["metadata"]["sheet_key"] == shown
    chords = [prim["text"] for page in result["layout"]["pages"]
              for prim in page["primitives"]
              if str(prim.get("meta", {}).get("role", "")).startswith("chord")]
    assert "".join(chords).startswith(shown)
