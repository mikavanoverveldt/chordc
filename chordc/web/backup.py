"""Back up the library as one zip, and merge such a zip back in.

The zip holds the folders and charts as they are, plus the compilations file,
so unzipping it also gives a working library folder.  Restoring never
overwrites: an identical chart is skipped and a different one under the same
name is added as "name (2)"; compilations follow the same rule.
"""

from __future__ import annotations

import base64
import binascii
import io
import json
import os
import secrets
import sys
import time
import zipfile
import zlib
from typing import Any, Optional

from .breaks import listed_breaks, shift_breaks
from .service import (TEXT_SUFFIXES, EditorService, ServiceError,
                      _compilation_name, _retry, decode_chart)

#: the largest zip that can be restored, and the request that carries it
MAX_ZIP_BYTES = 32 * 1024 * 1024
MAX_BODY_BYTES = MAX_ZIP_BYTES * 4 // 3 + 1024
MAX_CHARTS = 20_000
MAX_TOTAL_BYTES = 100 * 1024 * 1024  # unpacked, against zip bombs


def _read(service: EditorService, path: str) -> bytes:
    if service.storage == "drive":  # from the cache where possible
        return service._content(service._existing(path))
    return _retry(service.safe_path(path).read_bytes)


def backup_zip(service: EditorService) -> bytes:
    entries = service.entries()
    if not entries:
        raise ServiceError("there is nothing to back up yet")
    service._prefetch(entries)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for entry in entries:
            path = entry["path"]
            if entry["kind"] == "folder":
                archive.writestr(path + "/", b"")
                continue
            try:
                data = _read(service, path)
            except (OSError, ValueError) as exc:
                if getattr(exc, "status", None):  # Drive: sign in, offline
                    raise
                # An incomplete backup that looks complete would be worse.
                raise ServiceError(f"could not back up {path}: {exc}") from None
            # zip dates start in 1980
            changed = time.localtime(max(entry.get("mtime", 0), 315_600_000))
            info = zipfile.ZipInfo(path, changed[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
        try:
            books = service._load_compilations()["compilations"]
        except ServiceError:  # unreadable: keep the file as it is
            archive.writestr(service.COMPILATIONS, service._read_compilations())
        else:
            for book in books:  # Drive file ids mean nothing elsewhere
                for chart in book["charts"]:
                    chart.pop("id", None)
            if books:
                archive.writestr(service.COMPILATIONS, json.dumps(
                    {"version": 1, "compilations": books},
                    ensure_ascii=False, indent=2) + "\n")
    return buffer.getvalue()


def _name(info: zipfile.ZipInfo) -> str:
    """The entry's name; some zippers write UTF-8 without saying so."""
    if not info.flag_bits & 0x800:
        try:
            return info.filename.encode("cp437").decode("utf-8")
        except UnicodeError:
            pass
    return info.filename


def _parts(name: str, windows: bool) -> Optional[list[str]]:
    """A safe path as components, or None for what the library never lists."""
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".")]
    if (not parts or any(p.startswith(".") or "\0" in p for p in parts)
            or any(p.startswith("__") for p in parts[:-1])):
        return None
    if windows:  # names that Drive and the browser allow, but Windows not
        parts = ["".join("-" if c in '<>:"|?*' or c < " " else c
                         for c in part).rstrip(". ") or "-" for part in parts]
    return parts


def _same(a: bytes, b: bytes) -> bool:
    """Equal content; line endings and a BOM do not make a chart different."""
    if a == b:
        return True
    try:
        return decode_chart(a) == decode_chart(b)
    except UnicodeDecodeError:
        return False


def _open(encoded: Any) -> zipfile.ZipFile:
    try:
        data = base64.b64decode(encoded, validate=True)
        if len(data) > MAX_ZIP_BYTES:
            raise ServiceError("that zip is too large to restore")
        return zipfile.ZipFile(io.BytesIO(data))
    except (TypeError, zipfile.BadZipFile, NotImplementedError,
            UnicodeError, binascii.Error):
        raise ServiceError("that file is not a zip backup") from None


def restore_zip(service: EditorService, encoded: Any) -> dict:
    """Merge a base64 zip into the library; say what happened."""
    archive = _open(encoded)
    local = service.storage == "local"
    windows = local and os.name == "nt"
    # How names compare: only these folders ignore case.  The browser's and
    # Drive do not, and folding there would copy "song" next to "Song" again.
    fold = str.casefold if windows or local and sys.platform == "darwin" else str
    charts: list[tuple[str, list[str], zipfile.ZipInfo]] = []
    folders: list[list[str]] = []
    books_info = None
    for info in archive.infolist():
        name = _name(info)
        parts = _parts(name, windows)
        if name == service.COMPILATIONS:
            books_info = info
        elif parts and info.is_dir():
            folders.append(parts)
        elif (parts and not parts[-1].startswith("~$")
              and os.path.splitext(parts[-1])[1].lower() in TEXT_SUFFIXES):
            charts.append((name, parts, info))
    if not (charts or folders or books_info):
        raise ServiceError("there are no charts in that zip")
    if (len(charts) + len(folders) > MAX_CHARTS
            or sum(info.file_size for *_, info in charts) > MAX_TOTAL_BYTES):
        raise ServiceError("that zip is too large to restore")

    taken = {fold(entry["path"]): entry for entry in service.entries()}
    # Before any chart is added: adding one forgets old references to its path.
    before = service._compilations_or_none()
    restored: dict[str, str] = {}  # path in the zip -> path in the library
    copies: list[str] = []
    failures: list[str] = []
    added = skipped = 0

    def folder(parts: list[str]) -> str:
        """The library folder for ``parts``, created where missing."""
        path = ""
        for part in parts:
            stem = wanted = f"{path}/{part}" if path else part
            number = 2
            while taken.get(fold(wanted), {}).get("kind") == "file":
                wanted, number = f"{stem} ({number})", number + 1
            found = taken.get(fold(wanted))
            if not found:
                service.create(wanted, folder=True)
                found = taken[fold(wanted)] = {"path": wanted,
                                                    "kind": "folder"}
            path = found["path"]
        return path

    def chart(parts: list[str], info: zipfile.ZipInfo) -> str:
        nonlocal added, skipped
        if info.file_size > 2 * 1024 * 1024:
            raise ServiceError("the file is too large for a chart")
        try:
            data = archive.read(info)
        except (zipfile.BadZipFile, zlib.error, RuntimeError, EOFError):
            raise ServiceError("damaged or password protected") from None
        try:
            source = data.decode("utf-8")
        except UnicodeDecodeError:
            raise ServiceError("not UTF-8 text") from None
        parent = folder(parts[:-1])
        prefix = f"{parent}/" if parent else ""
        stem, suffix = os.path.splitext(parts[-1])
        path, number = prefix + parts[-1], 2
        while found := taken.get(fold(path)):
            if found["kind"] == "file" and _same(_read(service, found["path"]),
                                                 data):
                skipped += 1
                return found["path"]
            path, number = f"{prefix}{stem} ({number}){suffix}", number + 1
        path = service.create(path, source)["path"]
        taken[fold(path)] = {"path": path, "kind": "file"}
        added += 1
        if number > 2:
            copies.append(path)
        return path

    def attempt(what: str, action) -> Any:
        try:
            return action()
        except (OSError, ValueError) as exc:
            if getattr(exc, "status", None):  # Drive: stop; running again is safe
                raise
            failures.append(f"{what}: {exc}")
            return None

    for parts in folders:
        attempt("/".join(parts), lambda: folder(parts))
    for name, parts, info in charts:
        path = attempt(name, lambda: chart(parts, info))
        if path:
            restored[name] = path
    compilations = favourites = 0
    if books_info or (before and before["compilations"]):
        compilations, favourites = attempt("compilations", lambda: _restore_books(
            service, archive, books_info, before, restored, taken, fold)) or (0, 0)
    return {"ok": True, "added": added, "skipped": skipped, "copies": copies,
            "compilations": compilations, "favourites": favourites,
            "failures": failures}


def _restore_books(service: EditorService, archive: zipfile.ZipFile,
                   info: Optional[zipfile.ZipInfo], before: Optional[dict],
                   restored: dict[str, str], taken: dict,
                   fold) -> tuple[int, int]:
    """Add the zip's compilations and favourite stars that are not here
    already; how many of each."""
    books = []
    if info:
        if info.file_size > 4 * 1024 * 1024:
            raise ServiceError("the compilations file is too large")
        try:
            raw = archive.read(info)
        except (zipfile.BadZipFile, zlib.error, RuntimeError, EOFError):
            raise ServiceError("damaged or password protected") from None
        books = service._parse_compilations(raw)["compilations"]
    old = {book["id"]: book for book in (before or {}).get("compilations", [])}
    back = set(restored.values())
    added, starred, changed = 0, 0, False

    def plain(chart: dict) -> dict:  # a Drive file id is not the new file's
        return {key: value for key, value in chart.items() if key != "id"}

    def shape(book: dict) -> tuple:
        """What makes two compilations the same: songs, order and breaks."""
        here = [c["path"] for c in book["charts"] if fold(c["path"]) in taken]
        return ([fold(path) for path in here],
                [(item["name"], fold(item["before"] or "")) for item in
                 listed_breaks(book, set(here)).get("breaks", [])])

    with service._lock:
        data = service._load_compilations()
        # A compilation gets back the songs it listed before they were deleted.
        for book in data["compilations"]:
            if not (was := old.get(book["id"])):
                continue
            kept = {c["path"]: c for c in book["charts"]}
            stays = [c["path"] in kept or c["path"] in back
                     for c in was["charts"]]
            again = [kept.get(c["path"]) or plain(c)
                     for c, stay in zip(was["charts"], stays) if stay]
            again += [c for c in book["charts"] if c not in again]
            if len(again) > len(kept):
                shift_breaks(was, stays)
                book["charts"], changed = again, True
                if "breaks" in was:
                    book["breaks"] = was["breaks"]
        for book in books:
            members, stays = {}, []
            for chart in book["charts"]:
                path = restored.get(chart["path"])
                stays.append(bool(path) and path not in members)
                if path:
                    members[path] = {**plain(chart), "path": path}
            shift_breaks(book, stays)
            book["charts"] = list(members.values())
            if book["id"] == service.FAVOURITES:  # stars merge, never copy
                stars = next((b for b in data["compilations"]
                              if b["id"] == book["id"]), None)
                if stars is None:
                    stars = {**book, "charts": []}
                    data["compilations"].append(stars)
                have = {fold(c["path"]) for c in stars["charts"]}
                new = [c for c in book["charts"] if fold(c["path"]) not in have]
                stars["charts"] += new
                starred += len(new)
                changed = changed or bool(new)
                continue
            stem = name = book["name"].strip()
            number = 2
            while other := next((b for b in data["compilations"]
                                 if b["name"].casefold() == name.casefold()),
                                None):
                if shape(other) == shape(book):
                    break
                tail = f" ({number})"
                name, number = stem[:120 - len(tail)] + tail, number + 1
            else:
                data["compilations"].append({
                    **book, "id": secrets.token_hex(8),
                    "name": _compilation_name(data, name)})
                added, changed = added + 1, True
        if changed:
            service._save_compilations(data)
    return added, starred
