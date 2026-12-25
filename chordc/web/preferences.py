"""Editor preferences: one validated JSON document in the served folder.

The file name is fixed by the server (``chordc-editor.json``); request bodies
can never choose a path.  Unknown keys are preserved so older servers do not
destroy preferences written by a newer editor.  Bad values fall back per key
and are reported as issues instead of raising.

This module touches only the editor's own file.  ``chordc.yaml`` remains the
compiler configuration and is never read or written here.
"""

from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path
from typing import Any

PREFERENCES_FILENAME = "chordc-editor.json"
PREFERENCES_VERSION = 1

BUILTIN_THEMES = ("system", "light", "dark")
ACCENTS = ("red", "orange", "amber", "green", "teal", "blue", "violet", "pink")
AUTOSAVE_MODES = ("off", "draft", "file")
APP_FONTS = ("system", "serif", "mono")
EDITOR_FONTS = ("mono", "sans", "serif")
SIDEBAR_DEFAULTS = ("open", "closed", "remember")
NARROW_BEHAVIOURS = ("editor", "preview", "remember")

DEFAULT_PREFERENCES: dict[str, Any] = {
    "version": PREFERENCES_VERSION,
    "theme": "system",
    "accent": "red",
    "syntaxHighlighting": True,
    "autoCompile": True,
    "autoCompileDelayMs": 300,
    "autosave": "draft",
    "autosaveDelayMs": 1500,
    "splitRatio": 0.5,
    "appFont": "mono",
    "editorFont": "mono",
    "editorFontSize": 14,
    "reduceMotion": False,
    "sidebarDefault": "remember",
    "narrowBehaviour": "remember",
    "chartDefaults": {},
    "chartOverrides": {},
}


def default_preferences() -> dict[str, Any]:
    """A fresh deep copy of the defaults."""
    return copy.deepcopy(DEFAULT_PREFERENCES)


def _issue(field: str, message: str) -> dict[str, str]:
    return {"field": field, "message": message}


def normalize_preferences(raw: Any) -> tuple[dict[str, Any], list[dict]]:
    """Validate every known key, preserve unknown keys, report issues."""
    issues: list[dict] = []
    if not isinstance(raw, dict):
        return default_preferences(), [_issue("", "preferences must be a JSON object")]

    prefs: dict[str, Any] = copy.deepcopy(raw)

    version = raw.get("version", PREFERENCES_VERSION)
    if not isinstance(version, int) or isinstance(version, bool):
        issues.append(_issue("version", "version must be an integer"))
        version = PREFERENCES_VERSION
    prefs["version"] = version

    theme = raw.get("theme", "system")
    # An old custom theme becomes its light or dark base, silently;
    # ``customThemes`` itself is an unknown key and rides along untouched.
    custom = raw.get("customThemes")
    if (isinstance(theme, str) and theme not in BUILTIN_THEMES
            and isinstance(custom, list)):
        for item in custom:
            if isinstance(item, dict) and item.get("id") == theme:
                theme = "dark" if item.get("base") == "dark" else "light"
                break
    if theme not in BUILTIN_THEMES:
        issues.append(_issue("theme", "theme must be system, light or dark"))
        theme = "system"
    prefs["theme"] = theme

    accent = raw.get("accent", DEFAULT_PREFERENCES["accent"])
    if accent not in ACCENTS:
        issues.append(_issue("accent", "unknown accent colour"))
        accent = DEFAULT_PREFERENCES["accent"]
    prefs["accent"] = accent

    for key in ("syntaxHighlighting", "autoCompile", "reduceMotion"):
        value = raw.get(key, DEFAULT_PREFERENCES[key])
        if not isinstance(value, bool):
            issues.append(_issue(key, "expected true or false"))
            value = DEFAULT_PREFERENCES[key]
        prefs[key] = value

    def bounded_int(key: str, low: int, high: int) -> int:
        value = raw.get(key, DEFAULT_PREFERENCES[key])
        if isinstance(value, bool) or not isinstance(value, int):
            issues.append(_issue(key, "expected an integer"))
            return int(DEFAULT_PREFERENCES[key])
        if value < low or value > high:
            issues.append(_issue(key, f"clamped to {low}..{high}"))
            return max(low, min(high, value))
        return value

    prefs["autoCompileDelayMs"] = bounded_int("autoCompileDelayMs", 100, 2000)
    prefs["autosaveDelayMs"] = bounded_int("autosaveDelayMs", 300, 10000)

    autosave = raw.get("autosave", "draft")
    if autosave not in AUTOSAVE_MODES:
        issues.append(_issue("autosave", "autosave must be off, draft or file"))
        autosave = "draft"
    prefs["autosave"] = autosave

    ratio = raw.get("splitRatio", 0.5)
    if isinstance(ratio, bool) or not isinstance(ratio, (int, float)):
        issues.append(_issue("splitRatio", "expected a number"))
        ratio = 0.5
    elif not 0.2 <= float(ratio) <= 0.8:
        issues.append(_issue("splitRatio", "clamped to 0.2..0.8"))
        ratio = max(0.2, min(0.8, float(ratio)))
    prefs["splitRatio"] = round(float(ratio), 4)

    app_font = raw.get("appFont", DEFAULT_PREFERENCES["appFont"])
    if app_font not in APP_FONTS:
        issues.append(_issue("appFont", "unknown app font"))
        app_font = DEFAULT_PREFERENCES["appFont"]
    prefs["appFont"] = app_font

    editor_font = raw.get("editorFont", DEFAULT_PREFERENCES["editorFont"])
    if editor_font not in EDITOR_FONTS:
        issues.append(_issue("editorFont", "unknown editor font"))
        editor_font = DEFAULT_PREFERENCES["editorFont"]
    prefs["editorFont"] = editor_font

    editor_font_size = raw.get("editorFontSize",
                               DEFAULT_PREFERENCES["editorFontSize"])
    if (isinstance(editor_font_size, bool)
            or not isinstance(editor_font_size, (int, float))
            or not 10 <= float(editor_font_size) <= 24):
        issues.append(_issue("editorFontSize", "editor font size must be 10..24"))
        editor_font_size = DEFAULT_PREFERENCES["editorFontSize"]
    prefs["editorFontSize"] = round(float(editor_font_size))

    sidebar_default = raw.get("sidebarDefault",
                              DEFAULT_PREFERENCES["sidebarDefault"])
    if sidebar_default not in SIDEBAR_DEFAULTS:
        issues.append(_issue("sidebarDefault",
                             "sidebar default must be open, closed or remember"))
        sidebar_default = DEFAULT_PREFERENCES["sidebarDefault"]
    prefs["sidebarDefault"] = sidebar_default

    narrow_behaviour = raw.get("narrowBehaviour",
                               DEFAULT_PREFERENCES["narrowBehaviour"])
    if narrow_behaviour not in NARROW_BEHAVIOURS:
        issues.append(_issue("narrowBehaviour",
                             "narrow behaviour must be editor, preview or remember"))
        narrow_behaviour = DEFAULT_PREFERENCES["narrowBehaviour"]
    prefs["narrowBehaviour"] = narrow_behaviour

    def sparse(value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}
        return {str(name): item for name, item in value.items()
                if item is not None}

    raw_chart_defaults = raw.get("chartDefaults")
    if raw_chart_defaults is not None and not isinstance(raw_chart_defaults, dict):
        issues.append(_issue("chartDefaults", "chartDefaults must be an object"))
    prefs["chartDefaults"] = sparse(raw_chart_defaults)

    raw_overrides = raw.get("chartOverrides")
    if raw_overrides is not None and not isinstance(raw_overrides, dict):
        issues.append(_issue("chartOverrides", "chartOverrides must be an object"))
    chart_overrides: dict[str, dict[str, Any]] = {}
    if isinstance(raw_overrides, dict):
        for path, value in raw_overrides.items():
            if not isinstance(path, str):
                issues.append(_issue("chartOverrides", "chart path must be a string"))
                continue
            normalised = path.replace("\\", "/")
            if normalised.startswith("./"):
                normalised = normalised[2:]
            parts = normalised.split("/")
            if not normalised or normalised.startswith("/") or ".." in parts:
                issues.append(_issue(f"chartOverrides.{path}",
                                     "chart path must stay inside the folder"))
                continue
            chart_overrides[normalised] = sparse(value)
    prefs["chartOverrides"] = chart_overrides

    return prefs, issues


def load_preferences(path: Path | str) -> tuple[dict[str, Any], list[dict]]:
    """Read and validate the file; never raise on corrupt or unreadable data."""
    path = Path(path)
    if not path.exists():
        return default_preferences(), []
    try:
        raw = json.loads(path.read_text("utf-8"))
    except (OSError, UnicodeDecodeError):
        return default_preferences(), [_issue("", "could not read chordc-editor.json")]
    except json.JSONDecodeError:
        return default_preferences(), [_issue("", "chordc-editor.json is not valid JSON")]
    return normalize_preferences(raw)


def save_preferences(path: Path | str,
                     raw: Any) -> tuple[dict[str, Any], list[dict]]:
    """Normalise and atomically write the file. Returns what was stored."""
    path = Path(path)
    prefs, issues = normalize_preferences(raw)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(prefs, ensure_ascii=False, indent=2) + "\n"
    handle = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent,
        prefix=path.name + ".", suffix=".tmp", delete=False,
    )
    temp_name = handle.name
    try:
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
    return prefs, issues


__all__ = [
    "ACCENTS",
    "AUTOSAVE_MODES",
    "BUILTIN_THEMES",
    "DEFAULT_PREFERENCES",
    "PREFERENCES_FILENAME",
    "PREFERENCES_VERSION",
    "default_preferences",
    "load_preferences",
    "normalize_preferences",
    "save_preferences",
]
