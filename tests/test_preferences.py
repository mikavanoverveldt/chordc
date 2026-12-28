"""Preferences store tests."""

from __future__ import annotations

import json
from pathlib import Path

from chordc.web.preferences import (
    DEFAULT_PREFERENCES,
    PREFERENCES_FILENAME,
    default_preferences,
    load_preferences,
    normalize_preferences,
    save_preferences,
)


def test_defaults_are_complete():
    prefs = default_preferences()
    for key in ("version", "theme", "syntaxHighlighting", "autoCompile",
                "autoCompileDelayMs", "autosave", "autosaveDelayMs",
                "splitRatio"):
        assert key in prefs
    assert prefs["autosave"] == "draft"


def test_round_trip_preserves_unknown_keys(tmp_path: Path):
    target = tmp_path / "p.json"
    source = {
        "theme": "dark",
        "futureFlag": {"nested": [1, 2]},
        "chartDefaults": {"font_size": "L"},
    }
    stored, issues = save_preferences(target, source)
    assert issues == []
    loaded, load_issues = load_preferences(target)
    assert load_issues == []
    assert loaded == stored
    assert loaded["futureFlag"] == {"nested": [1, 2]}
    assert loaded["chartDefaults"] == {"font_size": "L"}
    assert loaded["theme"] == "dark"


def test_corrupt_file_falls_back_to_defaults(tmp_path: Path):
    target = tmp_path / "p.json"
    target.write_text("{not json", "utf-8")
    prefs, issues = load_preferences(target)
    assert prefs == DEFAULT_PREFERENCES
    assert issues and "not valid JSON" in issues[0]["message"]


def test_invalid_values_are_defaulted_or_clamped():
    prefs, issues = normalize_preferences({
        "version": "one",
        "theme": "does-not-exist",
        "syntaxHighlighting": "yes",
        "autoCompile": 1,
        "autoCompileDelayMs": 5,
        "autosave": "sometimes",
        "autosaveDelayMs": 999999,
        "splitRatio": 0.99,
        "chartDefaults": {"font_size": "S", "empty": None},
    })
    assert prefs["version"] == 1
    assert prefs["theme"] == "system"
    assert prefs["syntaxHighlighting"] is True
    assert prefs["autoCompile"] is True
    assert prefs["autoCompileDelayMs"] == 100
    assert prefs["autosave"] == "draft"
    assert prefs["autosaveDelayMs"] == 10000
    assert prefs["splitRatio"] == 0.8
    assert prefs["chartDefaults"] == {"font_size": "S"}
    fields = {item["field"] for item in issues}
    assert {"theme", "autoCompileDelayMs", "splitRatio"} <= fields


def test_save_is_atomic_and_leaves_no_temp_files(tmp_path: Path):
    target = tmp_path / PREFERENCES_FILENAME
    save_preferences(target, {"theme": "dark"})
    save_preferences(target, {"theme": "light"})
    assert json.loads(target.read_text("utf-8"))["theme"] == "light"
    assert sorted(path.name for path in tmp_path.iterdir()) == [PREFERENCES_FILENAME]


def test_old_custom_theme_becomes_its_base_and_is_kept():
    raw = {"theme": "paper",
           "customThemes": [{"id": "paper", "name": "Paper", "base": "dark",
                             "tokens": {"--bg": "#ffffff"}}]}
    prefs, issues = normalize_preferences(raw)
    assert issues == []
    assert prefs["theme"] == "dark"
    assert prefs["customThemes"] == raw["customThemes"]

    # A hand-edited entry cannot take over a built-in name.
    for name in ("system", "light", "dark"):
        clash = {"theme": name, "customThemes": [{"id": name, "base": "dark"}]}
        assert normalize_preferences(clash)[0]["theme"] == name

    prefs, issues = normalize_preferences({"theme": "paper"})
    assert prefs["theme"] == "system"
    assert [i["field"] for i in issues] == ["theme"]


def test_accent_is_one_of_eight():
    assert normalize_preferences({"accent": "blue"})[0]["accent"] == "blue"
    prefs, issues = normalize_preferences({"accent": "#ff0000"})
    assert prefs["accent"] == "red"
    assert [i["field"] for i in issues] == ["accent"]


def test_app_font_defaults_to_mono_but_keeps_a_saved_choice():
    assert normalize_preferences({})[0]["appFont"] == "mono"
    assert normalize_preferences({"appFont": "system"})[0]["appFont"] == "system"
