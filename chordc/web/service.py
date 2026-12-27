"""Editor filesystem and compile service.

The browser talks to this module through :mod:`chordc.web.app`.  It owns the
folder confinement and file operations, and delegates every chart operation to
:mod:`chordc.api`, the same JSON facade used by the CLI and tests.
"""

from __future__ import annotations

import base64
import functools
import hashlib
import json
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
import unicodedata
from pathlib import Path, PureWindowsPath
from typing import Any, Optional

from .. import api, progression, songmap
from ..chart_layout import LAYOUT_KEYS
from ..chordshapes import chord_shapes
from ..compile import RenderOptions, compile_source
from ..config import Settings, load_config
from ..duration import song_length
from ..lyric_search import search_lines
from ..midi import export_midi
from ..missing_keys import guess_key
from ..parser import parse
from ..preview_sync import sheet_map
from ..render_html import render_html_fragment, render_html_string
from ..render_pdf import render_pdf_bytes
from ..sections import sections
from ..set_book import compile_set
from ..text_export import chart_text
from ..transpose import transpose_source
from .breaks import (listed_breaks, place_breaks, shift_breaks, tidy_breaks,
                     valid_name)

TEXT_SUFFIXES = {".txt", ".text", ".chord", ".chart", ".crd", ".chords",
                 ".sheet"}

_TOKEN_TYPES = {
    "chord_root": "root", "chord_quality": "quality",
    "section_title": "section", "text_line": "text",
    "literal_line": "literal", "repeat_paren": "repeat",
    "repeat_count": "repeat", "nav": "navigation",
    "front_matter_key": "front_matter", "front_matter_value": "front_matter",
    "split_glue": "split_glue", "column_gap": "column_gap",
}

_VOCABULARY = {
    "roots": ["C", "C#", "Db", "D", "D#", "Eb", "E", "F", "F#", "Gb", "G",
              "G#", "Ab", "A", "A#", "Bb", "B"],
    "qualities": ["", "m", "7", "maj7", "m7", "6", "m6", "sus2", "sus4",
                  "add9", "dim", "dim7", "m7b5", "aug", "5", "9", "11", "13"],
    "frontMatterKeys": ["title", "artist", "kicker", "key", "capo", "tempo", "time",
                        "feel", "duration", "url", "date", "copyright", "ccli",
                        "lyrics", "map", "start", "tags", *LAYOUT_KEYS],
    "navigation": sorted({"fine", "d.c.", "dc", "d.s.", "ds", "$", "o",
                          "segno", "coda", "to coda", "al coda", "al fine",
                          "d.c. al fine", "d.c. al coda", "d.s. al coda"}),
    "directives": ["TAB", "TAB1", "TAB7", "STRUM", "RULER", "SOLID", "DASHED",
                   "DOTTED", "diamond", "fermata"],
    "sectionWords": ["Intro", "Verse", "Pre-Chorus", "Chorus", "Bridge",
                     "Solo", "Tag", "Outro", "Coda"],
    "palette": {str(i): colour for i, colour in enumerate(
        ["#000000", "#bf0d0d", "#4f8d08", "#2b4d8d", "#ff5e00", "#5acb65",
         "#4169e1", "#fec405", "#c4ea70", "#82bfe0"])},
}


def split_tags(value: str) -> list[str]:
    """``tags: wedding, swing`` as a list; ``[a, b]``, quotes and ``#a`` are fine."""
    tags: dict[str, str] = {}
    for item in re.sub(r"(^|\s)#(\s.*)?$", "", value).split(","):
        tag = " ".join(item.split()).strip("[]\"' ").lstrip("# ")
        if tag:
            tags.setdefault(tag.lower(), tag)
    return list(tags.values())


class ServiceError(ValueError):
    """A client error reported as HTTP 400."""


class ConflictError(ServiceError):
    """The chart changed on disk since the client read it (HTTP 409)."""

    def __init__(self, message: str, revision: Optional[str]):
        super().__init__(message)
        self.revision = revision


def revision_of(data: bytes) -> str:
    """Opaque content revision; mtimes are useless in synced folders."""
    return hashlib.sha256(data).hexdigest()


def decode_chart(data: bytes) -> str:
    """UTF-8 (Notepad's BOM dropped), newlines as ``Path.read_text``."""
    return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")


#: waits between attempts while a sync client or virus scanner holds a file
_RETRY_DELAYS = (0.05, 0.1, 0.2, 0.4, 0.8)


def _retry(action):
    for delay in _RETRY_DELAYS:
        try:
            return action()
        except PermissionError:
            time.sleep(delay)
    return action()


def _safe_reference(path: Any) -> bool:
    """Whether a stored path is a visible relative path in posix form."""
    return (isinstance(path, str) and "\x00" not in path and "\\" not in path
            and not PureWindowsPath(path).anchor
            and not any(part == "" or part.startswith(".")
                        for part in path.split("/")))


def _under(path: str, root: str) -> bool:
    return path == root or path.startswith(root + "/")


def _drop_references(data: dict, root: str) -> bool:
    """Forget ``root`` and everything below it; True if anything changed."""
    changed = False
    for book in data["compilations"]:
        stays = [not _under(c["path"], root) for c in book["charts"]]
        kept = [c for c, stay in zip(book["charts"], stays) if stay]
        shift_breaks(book, stays)
        changed = changed or len(kept) != len(book["charts"])
        book["charts"] = kept
    return changed


def _find_compilation(data: dict, compilation_id: Any) -> dict:
    for book in data["compilations"]:
        if book["id"] == compilation_id:
            return book
    raise FileNotFoundError("that compilation does not exist")


def _reordered(charts: list, order: list) -> list:
    """``charts`` with those named in ``order`` in that order. One it leaves
    out (not listed by the library right now) keeps its place."""
    rank = {path: index for index, path in enumerate(order)}
    named = iter(sorted((c for c in charts if c["path"] in rank),
                        key=lambda c: rank[c["path"]]))
    return [next(named) if c["path"] in rank else c for c in charts]


def _set_breaks(book: dict, breaks: Any) -> None:
    try:
        place_breaks(book, breaks)
    except ValueError as exc:
        raise ServiceError(str(exc)) from None


def _compilation_name(data: dict, name: Any, own: Optional[dict] = None) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ServiceError("a compilation name is required")
    name = name.strip()
    if len(name) > 120:
        raise ServiceError("compilation name is too long (max 120 characters)")
    if any(unicodedata.category(char) in ("Cc", "Cs") for char in name):
        raise ServiceError("compilation name contains an invalid character")
    if any(book is not own and book["name"].casefold() == name.casefold()
           for book in data["compilations"]):
        raise ServiceError("a compilation with that name exists")
    return name


def _locked(method):
    """Serialize folder mutations; the HTTP server is threaded."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


def tokens(source: Any) -> dict:
    text = source if isinstance(source, str) else ""
    payload = api.tokens(text)
    by_line: dict[int, list[dict]] = {}
    for span in payload.get("spans", []):
        if not isinstance(span, dict):
            continue
        line = int(span.get("line") or 0)
        start = max(0, int(span.get("col") or 1) - 1)
        end = max(0, int(span.get("col_end") or start + 2) - 1)
        if line <= 0 or end <= start:
            continue
        kind = str(span.get("type") or "unknown")
        by_line.setdefault(line, []).append({
            "start": start, "end": end,
            "type": _TOKEN_TYPES.get(kind, kind),
        })
    lines = []
    for index, raw in enumerate(text.split("\n")):
        spans = by_line.get(index + 1, [])
        if not spans:
            spans = ([{"start": 0, "end": len(raw), "type": "comment"}]
                     if raw.lstrip().startswith("#") else [])
        lines.append({"line": index + 1, "tokens": spans})
    return {"lines": lines}


def vocabulary() -> dict:
    return _VOCABULARY


def effective_options(source: Any, options: Any = None, settings=None) -> dict:
    payload = api.effective_options(
        source if isinstance(source, str) else "",
        options if isinstance(options, dict) else {}, settings=settings)
    defaults = {item["name"]: item.get("default")
                for item in api.schema()["options"]}
    return {"options": {
        name: {"value": item["value"], "provenance": item["source"],
               "default": defaults.get(name)}
        for name, item in payload.get("options", {}).items()
    }}


class EditorService:
    """Folder-confined editor service shared by the HTTP layer and tests."""

    storage = "local"
    TRASH_DIR = ".chordc-trash"
    TRASH_MAX_AGE = 7 * 24 * 60 * 60
    COMPILATIONS = "chordc-compilations.json"
    #: Id of the starred charts, kept as one more compilation so that renames,
    #: moves and deletes follow them.  Listed as each chart's ``favourite``.
    FAVOURITES = "favourites"

    def __init__(self, folder: Path | str, settings: Optional[Settings] = None,
                 config_path: Optional[str] = None):
        self.folder = Path(folder).expanduser().resolve()
        if not self.folder.is_dir():
            raise ValueError(f"not a folder: {self.folder}")
        self.base_settings = settings or load_config(config_path)
        self.config_path = config_path
        self._library_cache: dict[tuple, dict] = {}
        #: the last library listing, which ``chords:`` searches
        self._listed: list[dict] = []
        self._lock = threading.Lock()
        self._purge_trash()

    def _purge_trash(self) -> None:
        trash = self.folder / self.TRASH_DIR
        if not trash.is_dir() or trash.is_symlink():
            return
        cutoff = time.time() - self.TRASH_MAX_AGE
        try:
            entries = list(trash.iterdir())
        except OSError:  # a locked trash folder must not stop the editor
            return
        for entry in entries:
            try:
                if (entry.is_dir() and not entry.is_symlink()
                        and entry.stat().st_mtime < cutoff):
                    shutil.rmtree(entry)
            except OSError:
                continue

    @property
    def label(self) -> str:
        """What the page shows as the folder; also its draft storage key."""
        return str(self.folder)

    # -- paths ---------------------------------------------------------
    @staticmethod
    def clean_rel(rel: Any) -> str:
        """A relative, forward-slash path without ``..`` or hidden parts."""
        if not isinstance(rel, str) or not rel.strip():
            raise ServiceError("a path is required")
        rel = rel.strip().replace("\\", "/")
        if "\x00" in rel:
            raise ServiceError("path contains an invalid character")
        if Path(rel).is_absolute() or rel.startswith("/"):
            raise ServiceError("path must be relative to the editor folder")
        parts = [part for part in rel.split("/") if part not in ("", ".")]
        if ".." in parts:
            raise ServiceError("path must stay inside the editor folder")
        if any(part.startswith(".") for part in parts):
            raise ServiceError("hidden files are not editable")
        return "/".join(parts)

    @staticmethod
    def check_suffix(name: str) -> None:
        if os.path.splitext(name)[1].lower() not in TEXT_SUFFIXES:
            allowed = ", ".join(sorted(TEXT_SUFFIXES))
            raise ServiceError(f"only chart files can be edited ({allowed})")

    def safe_path(self, rel: Any, *, for_write: bool = False) -> Path:
        target = (self.folder / self.clean_rel(rel)).resolve()
        if target != self.folder and not target.is_relative_to(self.folder):
            raise ServiceError("path must stay inside the editor folder")
        if for_write:
            parent = target.parent.resolve()
            if parent != self.folder and not parent.is_relative_to(self.folder):
                raise ServiceError("path must stay inside the editor folder")
            if not parent.is_dir():
                raise ServiceError("parent folder does not exist")
        return target

    def _chart_path(self, rel: Any, *, for_write: bool = False) -> Path:
        path = self.safe_path(rel, for_write=for_write)
        self.check_suffix(path.name)
        return path

    def rel(self, path: Path) -> str:
        return path.relative_to(self.folder).as_posix()

    # -- file tree -----------------------------------------------------
    def entries(self) -> list[dict]:
        out: list[dict] = []
        for root, dirs, files in os.walk(self.folder):
            dirs[:] = sorted((d for d in dirs
                              if not d.startswith(".")
                              and not d.startswith("__")), key=str.lower)
            root_path = Path(root)
            if root_path != self.folder:
                out.append({"path": self.rel(root_path),
                            "name": root_path.name, "kind": "folder"})
            for name in sorted(files, key=str.lower):
                if (name.startswith((".", "~$"))  # ~$: Office lock files
                        or name.endswith((".pdf", ".pyc"))):
                    continue
                path = root_path / name
                if path.suffix.lower() not in TEXT_SUFFIXES:
                    continue
                try:
                    stat = path.stat()
                except OSError:
                    continue
                out.append({"path": self.rel(path), "name": name,
                            "kind": "file", "size": stat.st_size,
                            "mtime": stat.st_mtime})
        return out

    def _readable_chart(self, rel: Any) -> Path:
        path = self._chart_path(rel)
        if not path.is_file():
            raise FileNotFoundError(f"file not found: {path.name}")
        if path.stat().st_size > 4 * 1024 * 1024:
            raise ServiceError("file is too large to open in the editor")
        return path

    def read_chart(self, rel: Any) -> tuple[str, str]:
        path = self._readable_chart(rel)
        return self.rel(path), path.read_text("utf-8-sig")

    def read_data(self, rel: Any) -> tuple[str, bytes]:
        path = self._readable_chart(rel)
        return self.rel(path), _retry(path.read_bytes)

    def read_revision(self, rel: Any) -> tuple[str, str, str]:
        """``(path, source, revision)``, both from one read of the file."""
        path, data = self.read_data(rel)
        return path, decode_chart(data), revision_of(data)

    @_locked
    def write_chart(self, rel: Any, source: Any,
                    base_revision: Any = None) -> str:
        """Atomically save a chart.

        With ``base_revision``, raise :class:`ConflictError` and write nothing
        if the file no longer has that revision, unless it already holds
        exactly ``source``.
        """
        data = self._check_source(source).encode("utf-8")
        if base_revision is not None and not isinstance(base_revision, str):
            raise ServiceError("baseRevision must be text")
        path = self._chart_path(rel)

        def unchanged() -> bool:
            if base_revision is None:
                return False
            try:
                current = path.read_bytes()
            except FileNotFoundError:
                raise ConflictError(
                    f"{path.name} was deleted or moved outside this editor",
                    None) from None
            if current == data:
                return True
            if revision_of(current) != base_revision:
                raise ConflictError(
                    f"{path.name} was changed outside this editor",
                    revision_of(current))
            return False

        if _retry(unchanged):
            return self.rel(path)
        self._chart_path(rel, for_write=True)
        handle = tempfile.NamedTemporaryFile(
            mode="wb", dir=path.parent, prefix=path.name + ".",
            suffix=".tmp", delete=False)
        temp = Path(handle.name)

        def replace() -> None:
            # Checked on every attempt: the file may change while we wait.
            if not unchanged():
                temp.replace(path)

        try:
            with handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                _retry(replace)
            except PermissionError:
                raise PermissionError(
                    f"{path.name} is read-only or locked by another program; "
                    "nothing was saved") from None
        finally:
            try:
                _retry(lambda: temp.unlink(missing_ok=True))
            except OSError:
                pass  # never hide the real result; .tmp files are not listed
        return self.rel(path)

    def _check_source(self, source: Any) -> str:
        if not isinstance(source, str):
            raise ServiceError("source must be text")
        if len(source.encode("utf-8")) > 2 * 1024 * 1024:
            raise ServiceError("source is too large")
        return source

    @_locked
    def create(self, rel: Any, source: str = "", *, folder: bool = False) -> dict:
        path = (self.safe_path(rel, for_write=True) if folder
                else self._chart_path(rel, for_write=True))
        if path.exists():
            raise ServiceError("a file or folder with that name exists")
        if folder:
            path.mkdir()
            return {"ok": True, "path": self.rel(path), "kind": "folder"}
        source = self._check_source(source)
        data = self._compilations_or_none()
        if data and _drop_references(data, self.rel(path)):
            self._save_compilations(data)
        handle = path.open("x", encoding="utf-8", newline="")
        try:
            with handle:
                handle.write(source)
        except OSError:  # a full disk must not leave half a chart behind
            path.unlink(missing_ok=True)
            raise
        return {"ok": True, "path": self.rel(path), "kind": "file"}

    @_locked
    def rename(self, old: Any, new: Any) -> dict:
        source = self.safe_path(old)
        target = self.safe_path(new, for_write=True)
        if not source.exists():
            raise FileNotFoundError("that file does not exist")
        if target.exists():
            raise ServiceError("a file or folder with that name exists")
        data = self._compilations_or_none()
        before, after = self.rel(source), self.rel(target)
        _retry(lambda: source.rename(target))
        if data:
            changed = _drop_references(data, after)
            for book in data["compilations"]:
                for chart in book["charts"]:
                    if _under(chart["path"], before):
                        chart["path"] = after + chart["path"][len(before):]
                        changed = True
            if changed:
                try:
                    self._save_compilations(data)
                except OSError:
                    _retry(lambda: target.rename(source))
                    raise
        return {"ok": True, "path": after}

    @_locked
    def delete(self, rel: Any) -> dict:
        path = self.safe_path(rel)
        if not path.exists():
            raise FileNotFoundError("that file does not exist")
        if path.resolve() == self.folder:
            raise ServiceError("cannot delete the editor folder")
        if path.is_dir():
            for child in path.rglob("*"):
                if child.is_symlink():
                    raise ServiceError("folder contains a symlink; refusing")
        trash_id = self._new_trash_id()
        trash = self.folder / self.TRASH_DIR
        if trash.is_symlink():
            raise ServiceError("trash folder is a symlink; refusing")
        entry = trash / trash_id
        target = entry / path.relative_to(self.folder)
        target.parent.mkdir(parents=True, exist_ok=True)
        if path.is_dir():
            (entry / ".folder").write_text(self.rel(path), "utf-8")
        try:
            _retry(lambda: path.replace(target))
        except OSError:
            shutil.rmtree(entry, ignore_errors=True)  # holds no chart yet
            raise
        return {"ok": True, "path": rel, "trash_id": trash_id}

    def _new_trash_id(self) -> str:
        stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
        return f"{stamp}-{secrets.token_hex(6)}"

    def _restored_target(self, path: Path) -> Path:
        candidate = path.with_name(f"{path.stem} (restored){path.suffix}")
        counter = 2
        while candidate.exists():
            candidate = path.with_name(
                f"{path.stem} (restored {counter}){path.suffix}")
            counter += 1
        return candidate

    @_locked
    def restore(self, trash_id: Any) -> dict:
        if not isinstance(trash_id, str) or not trash_id.strip():
            raise ServiceError("a trash id is required")
        trash_id = trash_id.strip()
        if ("/" in trash_id or "\\" in trash_id or trash_id in (".", "..")
                or trash_id.startswith(".")):
            raise ServiceError("invalid trash id")
        trash = self.folder / self.TRASH_DIR
        if trash.is_symlink():
            raise ServiceError("trash folder is a symlink; refusing")
        trash_root = trash.resolve()
        entry = (trash_root / trash_id).resolve()
        if entry == trash_root or not entry.is_relative_to(trash_root):
            raise ServiceError("invalid trash id")
        if not entry.is_dir() or entry.is_symlink():
            raise FileNotFoundError("that deleted file is no longer available")
        restored: list[dict] = []
        renamed = False
        folder_marker = entry / ".folder"
        if folder_marker.is_symlink():
            raise ServiceError("trash entry contains a symlink; refusing")
        sources = ([entry / folder_marker.read_text("utf-8")]
                   if folder_marker.is_file() else sorted(entry.rglob("*")))
        for source in sources:
            if not source.resolve().is_relative_to(entry):
                raise ServiceError("path must stay inside the trash entry")
            if not source.exists() or source == entry:
                raise FileNotFoundError("that deleted file is no longer available")
            if not source.is_file() and not folder_marker.is_file():
                continue
            if source.is_symlink() or (source.is_dir() and any(
                    child.is_symlink() for child in source.rglob("*"))):
                raise ServiceError("trash entry contains a symlink; refusing")
            relative = source.relative_to(entry)
            target = self.safe_path(relative.as_posix())
            target.parent.mkdir(parents=True, exist_ok=True)
            actual = target
            was_renamed = False
            if actual.exists():
                actual = self._restored_target(actual)
                was_renamed = True
                renamed = True
            _retry(lambda: source.replace(actual))
            restored.append({
                "original": relative.as_posix(),
                "path": self.rel(actual),
                "renamed": was_renamed,
            })
        if not restored:
            raise FileNotFoundError("that deleted file is no longer available")
        shutil.rmtree(entry, ignore_errors=True)
        return {"ok": True, "trash_id": trash_id, "restored": restored,
                "renamed": renamed}

    # -- compilations --------------------------------------------------
    def _load_compilations(self) -> dict:
        """The stored document; a new one if nothing is stored yet."""
        raw = self._read_compilations()
        if raw is None:
            return {"version": 1, "compilations": []}
        return self._parse_compilations(raw)

    def _read_compilations(self) -> Optional[bytes]:
        try:
            return _retry((self.folder / self.COMPILATIONS).read_bytes)
        except FileNotFoundError:
            return None
        except OSError:
            raise ServiceError(f"could not read {self.COMPILATIONS}") from None

    def _parse_compilations(self, raw: bytes) -> dict:
        """Entries with unsafe paths are left out."""
        try:
            data = json.loads(raw.decode("utf-8-sig"))
        except (ValueError, RecursionError):
            raise ServiceError(
                f"{self.COMPILATIONS} is not valid JSON") from None
        books = data.get("compilations") if isinstance(data, dict) else None
        if not (isinstance(books, list) and data.get("version") == 1 and all(
                isinstance(book, dict) and isinstance(book.get("id"), str)
                and isinstance(book.get("name"), str)
                and isinstance(book.get("charts"), list) for book in books)):
            raise ServiceError(
                f"{self.COMPILATIONS} is not in a format this editor knows")
        for book in books:
            charts = {}
            stays = []
            for chart in book["charts"]:
                stays.append(isinstance(chart, dict)
                             and _safe_reference(chart.get("path"))
                             and chart["path"] not in charts)
                if stays[-1]:
                    charts[chart["path"]] = chart
            tidy_breaks(book)
            shift_breaks(book, stays)
            book["charts"] = list(charts.values())
        return data

    def _compilations_or_none(self) -> Optional[dict]:
        """For file operations, which a broken compilations file must not stop."""
        try:
            return self._load_compilations()
        except ServiceError:
            return None

    def _save_compilations(self, data: dict) -> None:
        self._write_compilations(
            (json.dumps(data, ensure_ascii=False, indent=2)
             + "\n").encode("utf-8"))

    def _write_compilations(self, payload: bytes) -> None:
        path = self.folder / self.COMPILATIONS
        handle = tempfile.NamedTemporaryFile(
            mode="wb", dir=self.folder, prefix=path.name + ".",
            suffix=".tmp", delete=False)
        temp = Path(handle.name)
        try:
            with handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            _retry(lambda: temp.replace(path))
        finally:
            try:
                _retry(lambda: temp.unlink(missing_ok=True))
            except OSError:
                pass  # never hide the real result

    def _reference_path(self, rel: Any) -> str:
        """The stored form of a chart path; the chart need not exist."""
        return self.rel(self._chart_path(rel))

    def _new_reference(self, rel: Any) -> str:
        """The stored form of the path of a chart that exists."""
        path = self._chart_path(rel)
        if not path.is_file():
            raise FileNotFoundError(f"file not found: {path.name}")
        return self.rel(path)

    @_locked
    def create_compilation(self, name: Any, charts: Any = None,
                           breaks: Any = None) -> dict:
        """Charts need not exist, so that a deleted compilation can be undone."""
        data = self._load_compilations()
        name = _compilation_name(data, name)
        charts = [] if charts is None else charts
        if not isinstance(charts, list):
            raise ServiceError("charts must be a list")
        entries: dict[str, dict] = {}
        for chart in charts:
            if not (isinstance(chart, dict)
                    and _safe_reference(chart.get("path"))):
                raise ServiceError("each chart needs a relative path")
            path = self._reference_path(chart["path"])
            entries.setdefault(path, {"path": path, **(
                {"copy": True} if chart.get("copy") is True else {})})
        book = {"id": secrets.token_hex(8), "name": name,
                "charts": list(entries.values())}
        if breaks is not None:
            _set_breaks(book, breaks)
        data["compilations"].append(book)
        self._save_compilations(data)
        return {"ok": True, "id": book["id"], "name": name}

    def setlist_pdf(self, compilation_id: Any) -> bytes:
        """The compilation's songs and breaks, in set order, as a stage list."""
        from ..setlist import setlist_pdf
        book = _find_compilation(self._load_compilations(), compilation_id)
        songs, stays = [], []
        for chart in book["charts"]:
            stays.append(True)
            try:
                songs.append(self.read_revision(chart["path"])[:2])
            except FileNotFoundError:
                stays[-1] = False  # deleted outside the editor, hidden there too
        shift_breaks(book, stays)
        breaks = [(item["at"], item["name"]) for item in book.get("breaks", [])]
        return setlist_pdf(songs, book["name"], self.base_settings, breaks)

    @_locked
    def update_compilation(self, compilation_id: Any, name: Any = None,
                           add: Any = None, remove: Any = None,
                           order: Any = None, breaks: Any = None) -> dict:
        data = self._load_compilations()
        if compilation_id == self.FAVOURITES and not any(
                book["id"] == compilation_id for book in data["compilations"]):
            data["compilations"].append(
                {"id": compilation_id, "name": "\u2605", "charts": []})
        book = _find_compilation(data, compilation_id)
        add, remove, order = ([] if value is None else value
                              for value in (add, remove, order))
        if not (isinstance(add, list) and isinstance(remove, list)
                and all(isinstance(path, str) for path in remove)):
            raise ServiceError("add and remove must be lists of paths")
        if not (isinstance(order, list)
                and all(isinstance(path, str) for path in order)):
            raise ServiceError("order must be a list of paths")
        # An item is a path, or {"path", "copy"} to bring a copy back as one.
        add = [item if isinstance(item, dict) else {"path": item} for item in add]
        if not all(isinstance(item.get("path"), str) for item in add):
            raise ServiceError("add and remove must be lists of paths")
        new_name = (book["name"] if name is None
                    else _compilation_name(data, name, book))
        wanted: dict[str, dict] = {}
        for item in add:
            path = self._new_reference(item["path"])
            wanted.setdefault(path, {"path": path, **(
                {"copy": True} if item.get("copy") is True else {})})
        charts = {chart["path"]: chart for chart in book["charts"]}
        removed = [path for path in dict.fromkeys(remove)
                   if charts.pop(path, None) is not None]
        added = [path for path in wanted if path not in charts]
        charts.update((path, wanted[path]) for path in added)
        entries = _reordered(list(charts.values()), order)
        if (entries != book["charts"] or new_name != book["name"]
                or breaks is not None):
            shift_breaks(book, [c["path"] not in removed for c in book["charts"]])
            book["name"] = new_name
            book["charts"] = entries
            if breaks is not None:
                _set_breaks(book, breaks)
            self._save_compilations(data)
        return {"ok": True, "id": book["id"], "name": new_name,
                "added": added, "removed": removed}

    @_locked
    def delete_compilation(self, compilation_id: Any) -> dict:
        data = self._load_compilations()
        book = _find_compilation(data, compilation_id)
        data["compilations"].remove(book)
        self._save_compilations(data)
        return {"ok": True, "compilation": {"name": book["name"],
                                            "charts": book["charts"],
                                            **listed_breaks(book)}}

    @_locked
    def copy_for_compilation(self, compilation_id: Any, rel: Any,
                             source: Any) -> dict:
        """Save ``source`` as a new chart that replaces ``rel`` in one book."""
        data = self._load_compilations()
        book = _find_compilation(data, compilation_id)
        chart = next((c for c in book["charts"] if c["path"] == rel), None)
        if chart is None:
            raise ServiceError("that chart is not in this compilation")
        payload = self._check_source(source).encode("utf-8")
        original = Path(chart["path"])
        stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_",
                      f"{original.stem} ({book['name']})").lstrip(". ")
        # File names are limited in bytes on some systems.
        stem = stem.encode("utf-8")[:180].decode("utf-8", "ignore").rstrip()
        path = self._create_copy(stem, original.suffix, payload)
        try:
            _drop_references(data, path)
            chart.update(path=path, copy=True)
            self._save_compilations(data)
        except BaseException:
            self._discard_copy(path)
            raise
        return {"ok": True, "path": path, "revision": revision_of(payload)}

    def _create_copy(self, stem: str, suffix: str, payload: bytes) -> str:
        """Write a new chart under a free name and return its path."""
        # The library root: next to the original it would be listed twice.
        target = self._chart_path(stem + suffix, for_write=True)
        counter = 2
        while True:
            if not target.exists():
                try:
                    handle = target.open("xb")
                    break
                except FileExistsError:
                    pass
            target = self._chart_path(f"{stem} {counter}{suffix}")
            counter += 1
        path = self.rel(target)
        try:
            with handle:
                handle.write(payload)
        except BaseException:
            self._discard_copy(path)
            raise
        return path

    def _discard_copy(self, path: str) -> None:
        _retry(lambda: (self.folder / path).unlink(missing_ok=True))

    def list_tree(self) -> dict:
        entries = self.entries()
        return {"folder": self.label, "storage": self.storage,
                "entries": entries}

    def after_save(self, rel: str, source: str, options: Any,
                   pdf: bool) -> None:
        """Hook for libraries that keep a PDF next to the chart."""

    def flush(self, timeout: float = 0) -> None:
        """Wait for background work; a local folder has none."""

    def _prefetch(self, entries: list[dict]) -> None:
        """Hook to fetch many chart contents before they are summarised."""

    def _library_source(self, entry: dict) -> str:
        return self.read_chart(entry["path"])[1]

    def _library_chart(self, entry: dict) -> tuple[dict, bool]:
        """Summarise one chart; the flag says whether it may be cached."""
        path = entry["path"]
        folder = path.rsplit("/", 1)[0] if "/" in path else ""
        try:
            source = self._library_source(entry)
            doc = parse(source, german=self.base_settings.german_read())
        except Exception as exc:
            return {
                "path": path, "name": entry["name"], "title": entry["name"],
                "artist": "", "tags": [], "key": "", "capo": None, "tempo": "", "pages": 0,
                "warnings": 1, "errors": 1, "lyrics": False,
                "edited": entry.get("mtime", 0.0), "size": entry.get("size", 0),
                "folder": folder, "status": "error", "error": str(exc),
            }, not isinstance(exc, OSError)  # locks and offline files pass
        title = str(getattr(doc, "title", "") or "").strip() or Path(entry["name"]).stem
        artist = str(getattr(doc, "artist", "") or "").strip()
        key = str(getattr(doc, "key", "") or "").strip()
        capo = getattr(doc, "capo", None)
        if isinstance(capo, str) and capo.isdigit():
            capo = int(capo)
        if not isinstance(capo, int):
            capo = None
        seconds, estimated = song_length(doc)
        guess = None if key else guess_key(doc, self.base_settings.german_read())
        pages = warnings = errors = 0
        error = ""
        try:
            _layout, result = compile_source(source, self.base_settings, RenderOptions())
            pages = len(result.pages)
            for item in api.diagnostics(result):
                if item.get("severity") == "error":
                    errors += 1
                else:
                    warnings += 1
        except Exception as exc:
            errors = 1
            error = f"{type(exc).__name__}: {exc}"
        status = "error" if errors else ("warning" if warnings else "clean")
        return {
            "path": path, "name": entry["name"], "title": title,
            "artist": artist, "key": key, "capo": capo,
            "tempo": str(getattr(doc, "tempo", "") or "").strip(), "pages": pages,
            "seconds": seconds, "estimated": estimated,
            "tags": split_tags(doc.tags),
            "warnings": warnings, "errors": errors,
            "lyrics": bool(getattr(doc, "lyrics", "")),
            "words": search_lines(doc),
            "edited": entry.get("mtime", 0.0), "size": entry.get("size", 0),
            "folder": folder, "status": status,
            **({"error": error} if error else {}),
            **({"guess": guess} if guess else {}),
        }, True

    def library(self) -> dict:
        charts: list[dict] = []
        folders: list[dict] = []
        cache: dict[tuple, dict] = {}
        entries = self._listed = self.entries()
        self._prefetch(entries)
        for entry in entries:
            if entry["kind"] == "folder":
                folders.append({"path": entry["path"], "name": entry["name"]})
                continue
            path = entry["path"]
            if "revision" in entry:  # remote: the listing knows the content
                key = (path, entry["revision"], entry.get("mtime"))
            else:
                try:
                    stat = (self.folder / path).stat()
                    key = (path, stat.st_mtime_ns, stat.st_size)
                except OSError:
                    key = (path, 0, int(entry.get("size") or 0))
            chart = self._library_cache.get(key)
            cacheable = True
            if chart is None:
                chart, cacheable = self._library_chart(entry)
            if cacheable:
                cache[key] = chart
            charts.append(chart)
        self._library_cache = cache
        recent = sorted(charts, key=lambda item: item["edited"], reverse=True)[:6]
        compilations: list[dict] = []
        problem = {}
        try:
            books = self._load_compilations()["compilations"]
        except ServiceError as exc:
            books = []
            problem = {"compilationsError": str(exc)}
        listed = {chart["path"] for chart in charts}
        favourites: set[str] = set()
        for book in sorted(books, key=lambda item: item["name"].casefold()):
            present = [c for c in book["charts"] if c["path"] in listed]
            if book["id"] == self.FAVOURITES:
                favourites = {c["path"] for c in present}
                continue
            compilations.append({
                "id": book["id"], "name": book["name"],
                "charts": [c["path"] for c in present],
                "copies": [c["path"] for c in present if c.get("copy") is True],
                **listed_breaks(book, listed),
            })
        return {
            "ok": True,
            "folder": self.label,
            "storage": self.storage,
            "charts": [{**c, "favourite": True} if c["path"] in favourites
                       else c for c in charts],
            "folders": folders,
            "recent": recent,
            "compilations": compilations,
            **problem,
            "counts": {
                "charts": len(charts),
                "folders": len(folders),
                "warnings": sum(item["warnings"] for item in charts),
                "errors": sum(item["errors"] for item in charts),
                "lyrics": sum(1 for item in charts if item["lyrics"]),
            },
        }

    def _search_entries(self) -> list[dict]:
        return self._listed or self.entries()

    def search_chords(self, query: str) -> dict:
        """Charts playing a progression, with the sections it is in."""
        german = self.base_settings.german_read()
        wanted = progression.read_query(query, german)
        matches = {}
        for entry in self._search_entries():
            if entry["kind"] == "folder":
                continue
            try:
                found = progression.find(
                    self._library_source(entry), wanted, german)
            except Exception:
                continue  # the library row already reports a broken chart
            if found is not None:
                matches[entry["path"]] = found
        return {"ok": True, "matches": matches}

    # -- compile / export ---------------------------------------------
    def _options(self, options: Any) -> dict:
        values = dict(options) if isinstance(options, dict) else {}
        if self.config_path:
            values.setdefault("config", self.config_path)
        return values

    def compile_payload(self, source: Any, options: Any = None) -> dict:
        started = time.perf_counter()
        source = self._check_source(source)
        try:
            settings, render = api._split_options(self._options(options),
                                                  self.base_settings)
            lay, result = compile_source(source, settings, render)
        except ValueError as exc:
            raise ServiceError(str(exc)) from None
        layout = api.layout_json(result)
        rows = [{"page": row["page"], "line": row["src"]["line"],
                 "top": round(row["top"], 2), "bottom": round(row["bottom"], 2),
                 "bars": info.length}
                for row, info in zip(layout["rows"], result.rows)]
        spots, rows = sheet_map(source, result, settings, rows)
        pdf = render_pdf_bytes(result, settings, title=lay.title,
                               artist=lay.artist)
        return {
            "ok": True,
            "html": render_html_fragment(result, settings),
            "pdf_base64": base64.b64encode(pdf).decode("ascii"),
            "diagnostics": api.diagnostics(result),
            "rows": rows,
            "spots": spots,
            "sections": sections(result.pages),
            "replays": songmap.replays(lay),
            "chords": chord_shapes(lay, result),
            "pages": len(result.pages),
            "pageSize": {"width": result.pages[0].width,
                         "height": result.pages[0].height}
            if result.pages else {"width": 595.28, "height": 841.89},
            "metadata": result.metadata,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        }

    def export_bytes(self, source: Any, options: Any, fmt: Any,
                     filename: Any = None) -> tuple[bytes, str, str]:
        source = self._check_source(source)
        values = self._options(options)
        try:
            settings, render = api._split_options(values, self.base_settings)
        except ValueError as exc:
            raise ServiceError(str(exc)) from None
        if fmt == "pdf":
            lay, result = compile_source(source, settings, render)
            data = render_pdf_bytes(result, settings, title=lay.title,
                                    artist=lay.artist)
            return data, "application/pdf", self.download_name(filename, ".pdf")
        if fmt == "html":
            _, result = compile_source(source, settings, render)
            data = render_html_string(
                result, settings,
                title=result.metadata.get("title", "")).encode("utf-8")
            return data, "text/html; charset=utf-8", \
                self.download_name(filename, ".html")
        if fmt == "txt":
            out = transpose_source(
                source, render.transpose or 0, key=render.key,
                source_key=render.source_key, german=settings.german_read())
            return out.encode("utf-8"), "text/plain; charset=utf-8", \
                self.download_name(filename, ".txt")
        if fmt in ("midi", "midi-click"):
            data, _ = export_midi(source, settings, render,
                                  click=fmt == "midi-click")
            return data, "audio/midi", self.download_name(filename, ".mid")
        if fmt == "chat":
            out = chart_text(source, settings, render)
            return out.encode("utf-8"), "text/plain; charset=utf-8", \
                self.download_name(filename, ".txt")
        if fmt == "warnings":
            _, result = compile_source(source, settings, render)
            data = json.dumps(api.diagnostics(result), indent=2).encode("utf-8")
            return data, "application/json; charset=utf-8", \
                self.download_name(filename, ".json")
        raise ServiceError(
            "format must be pdf, html, txt, chat, midi, midi-click or warnings")

    def export_set(self, charts: Any, options: Any, contents: Any,
                   title: Any, breaks: Any = None, cover: Any = False,
                   odd: Any = False) -> tuple[bytes, str, str]:
        """``charts`` are ``{name, source, options}`` in playing order;
        ``breaks`` are ``{at, name}``, a heading before chart number ``at``.
        ``cover`` adds a title page; ``odd`` starts each song on an odd page."""
        if not (isinstance(charts, list) and charts
                and all(isinstance(chart, dict) for chart in charts)):
            raise ServiceError("there are no songs to export")
        breaks = [] if breaks is None else breaks
        if not (isinstance(breaks, list) and all(
                isinstance(item, dict) and valid_name(item.get("name"))
                and type(item.get("at")) is int
                and 0 <= item["at"] <= len(charts) for item in breaks)):
            raise ServiceError("each break needs a place and a name")
        title = str(title or "").strip() or "Set"
        try:
            settings, _ = api._split_options(self._options(options),
                                             self.base_settings)
            songs = []
            for chart in charts:
                songs.append((
                    str(chart.get("name") or "chart"),
                    self._check_source(chart.get("source")),
                    *api._split_options(self._options(chart.get("options")),
                                        self.base_settings)))
            result = compile_set(
                songs, settings, title, contents is not False,
                sorted(((item["at"], item["name"].strip()) for item in breaks),
                       key=lambda item: item[0]),
                cover=bool(cover), odd=bool(odd))
        except ValueError as exc:
            raise ServiceError(str(exc)) from None
        data = render_pdf_bytes(result, settings, title=title)
        return data, "application/pdf", self.download_name(title, ".pdf")

    @staticmethod
    def download_name(filename: Any, suffix: str) -> str:
        name = os.path.basename(str(filename or "chord-sheet"))
        name = re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip(" ._") or \
            "chord-sheet"
        for known in sorted(TEXT_SUFFIXES | {suffix}, key=len, reverse=True):
            if name.lower().endswith(known):
                name = name[:-len(known)]
                break
        return (name[:100].strip(" ._") or "chord-sheet") + suffix
