"""The editor in its own window: ``chordc app`` (pywebview around the server).

The front end keeps drafts and tabs in localStorage, which belongs to one
origin *including the port*.  So the port is chosen once and never changes
silently, website data is kept on disk, and only one copy may run.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from .config import config_dir, known_folder, load_config
from .web.app import create_server
from .web.drive import DriveAccount
from .web.preferences import PREFERENCES_FILENAME, load_preferences
from .web.service import EditorService

TITLE = "chordc"
HOST = "127.0.0.1"
PORTS = range(47615, 47635)

# A synthetic event asks the page whether leaving would lose unsaved work.
_DIRTY_JS = ("(()=>{const e=new Event('beforeunload',{cancelable:true});"
             "window.dispatchEvent(e);return e.defaultPrevented})()")
_FREEZE_JS = ("document.activeElement&&document.activeElement.blur();"
              "document.body.inert=true")
_THAW_JS = "document.body.inert=false"
# We have already asked, so WebView2 must not ask again on navigation.
_SILENCE_JS = ("BeforeUnloadEvent.prototype.preventDefault=()=>{};"
               "Object.defineProperty(BeforeUnloadEvent.prototype,"
               "'returnValue',{set(){},get(){return ''}})")


class DesktopError(Exception):
    """A start-up problem to show to the user."""


def documents_dir() -> Path:
    return (known_folder("FDD39AD0-238F-46AF-ADB4-6C85480369C7")
            or Path.home() / "Documents")


def read_state(directory: Path) -> dict:
    try:
        data = json.loads((directory / "desktop.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_state(directory: Path, **values) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    temp = directory / "desktop.json.tmp"
    temp.write_text(json.dumps({**read_state(directory), **values}, indent=2),
                    "utf-8")
    temp.replace(directory / "desktop.json")


def library_folder(directory: Path) -> tuple[Path, str]:
    """The folder to open, and a warning when the remembered one is missing."""
    saved = read_state(directory).get("folder")
    if isinstance(saved, str) and saved and Path(saved).is_dir():
        return Path(saved), ""
    default = documents_dir() / TITLE
    default.mkdir(parents=True, exist_ok=True)
    warning = (f"Your library folder is not available:\n{saved}\n\n"
               f"Opening {default} for now. The choice is kept, so restart "
               "chordc once the folder is back.") if saved else ""
    return default, warning


def opens_drive(directory: Path) -> bool:
    """Start in Google Drive: it was used last and is still signed in."""
    return (read_state(directory).get("storage") == "drive"
            and DriveAccount(directory).connected)


def port_free(port: int) -> bool:
    # The server sets SO_REUSEADDR, which on Windows lets it bind a port that
    # another program is already serving, so check before handing it over.
    with socket.socket() as probe:
        probe.settimeout(0.5)
        if probe.connect_ex((HOST, port)) == 0:
            return False
    with socket.socket() as probe:
        if os.name != "nt":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((HOST, port))
        except OSError:
            return False
    return True


def stable_port(directory: Path) -> int:
    saved = read_state(directory).get("port")
    if isinstance(saved, int):
        if port_free(saved):
            return saved
        raise DesktopError(
            f"Another program is using port {saved}. Close it and start chordc "
            "again.\n\nchordc will not switch ports by itself, because your "
            "unsaved drafts are stored under this one.")
    for port in PORTS:
        if port_free(port):
            write_state(directory, port=port)
            return port
    raise DesktopError(f"No free port between {PORTS[0]} and {PORTS[-1]}.")


def bring_forward(directory: Path) -> bool:
    """Show the window of the copy using ``directory``, if it has one open.

    A closing copy has hidden its window, so it does not count.
    """
    if sys.platform != "win32":
        return False
    state = read_state(directory)
    if not isinstance(state.get("hwnd"), int):
        return False
    user32 = ctypes.windll.user32
    hwnd = ctypes.c_void_p(state["hwnd"])
    pid, title = ctypes.c_ulong(), ctypes.create_unicode_buffer(64)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    user32.GetWindowTextW(hwnd, title, len(title))
    # Window handles get reused, so check it is still that chordc window.
    if (pid.value != state.get("pid") or title.value != TITLE
            or not user32.IsWindowVisible(hwnd)):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindowAsync(hwnd, 9)  # SW_RESTORE
    return bool(user32.SetForegroundWindow(hwnd))


def single_instance(directory: Path, wait: float = 15.0,
                    give_up=lambda: False):
    """An open, locked file (keep it referenced), or ``None`` if taken.

    Waits a little because a closing copy stays alive to flush its drafts,
    unless ``give_up()`` says the other copy is there to stay.
    """
    directory.mkdir(parents=True, exist_ok=True)
    handle = open(directory / "lock", "a+b")
    deadline = time.monotonic() + wait
    while True:
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return handle
        except OSError:
            if give_up() or time.monotonic() >= deadline:
                handle.close()
                return None
            time.sleep(0.25)


def _message(text: str, *, confirm: bool = False) -> bool:
    """A native message box; with ``confirm``, True means OK."""
    if sys.platform == "win32":
        # OK/Cancel or OK, warning icon, in front of the app window.
        flags = (0x1 | 0x100 if confirm else 0x0) | 0x30 | 0x50000
        return ctypes.windll.user32.MessageBoxW(None, text, TITLE, flags) == 1
    print(text, file=sys.stderr)
    return False


def require_webview2() -> None:
    """Without WebView2 pywebview falls back to IE, which shows a blank page."""
    if sys.platform != "win32":
        return
    from webview.guilib import initialize

    # What webview.start() does first; no window exists yet.
    if initialize().renderer != "edgechromium":
        raise DesktopError(
            "chordc needs the Microsoft Edge WebView2 Runtime, which was not "
            "found on this computer.\n\nInstall it from:\n"
            "https://developer.microsoft.com/microsoft-edge/webview2/\n\n"
            "Then start chordc again.")


def _colorref(colour: str) -> int:
    """``#rgb`` or ``#rrggbb`` as a Windows 0x00BBGGRR value."""
    digits = colour.strip().lstrip("#")
    if len(digits) == 3:
        digits = "".join(d * 2 for d in digits)
    if len(digits) != 6:
        raise ValueError(f"not a colour: {colour!r}")
    value = int(digits, 16)
    return (value & 0xFF) << 16 | (value & 0xFF00) | value >> 16


def _paint_title_bar(hwnd: int, background: str, text: str) -> None:
    """Colour the native title bar; Windows 10 only follows light or dark."""
    fill, ink = _colorref(background), _colorref(text)
    dark = sum((fill >> shift) & 0xFF for shift in (0, 8, 16)) < 3 * 128
    # Dark mode (for the window buttons), caption colour, caption text colour.
    for attribute, value in ((20, int(dark)), (35, fill), (36, ink)):
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), attribute,
            ctypes.byref(ctypes.c_int(value)), 4)


def _allow_downloads(window, origin: str) -> None:
    """Skip WebView2's "download multiple files" prompt on the second export."""
    from Microsoft.Web.WebView2.Core import (CoreWebView2PermissionKind,
                                             CoreWebView2PermissionState)
    from System import Action

    form = window.native
    form.Invoke(Action(lambda: form.webview.CoreWebView2.Profile
                       .SetPermissionStateAsync(
                           CoreWebView2PermissionKind.MultipleAutomaticDownloads,
                           origin, CoreWebView2PermissionState.Allow)))


class Desktop:
    """What the window does when it is about to leave the current page."""

    def __init__(self, server, directory: Path, config: Optional[str] = None):
        self.server, self.directory, self.config = server, directory, config
        self.window = None
        self.loaded = False
        self.closing = False
        self.fullscreen = False
        self.busy = threading.Lock()

    def _delay(self) -> float:
        preferences, _ = load_preferences(
            self.server.app.folder / PREFERENCES_FILENAME)
        return preferences["autosaveDelayMs"] / 1000

    def settle(self) -> bool:
        """Let pending autosaves run; False if the user wants to stay."""
        if not self.loaded:
            return True
        self.window.run_js(_FREEZE_JS)
        delay = self._delay()
        if self.window.run_js(_DIRTY_JS):
            time.sleep(delay + 0.2)
            if self.window.run_js(_DIRTY_JS) and not _message(
                    "There are unsaved changes that will be lost.\n\n"
                    "Continue anyway?", confirm=True):
                self.window.run_js(_THAW_JS)
                return False
        return True

    def _flush(self) -> None:
        # Draft autosave is debounced; 1 s more covers hidden-window throttling.
        if self.loaded:
            time.sleep(self._delay() + 1.2)

    def on_closing(self) -> bool:
        if self.closing:
            return True
        threading.Thread(target=self.close).start()
        return False

    def close(self) -> None:
        if not self.busy.acquire(blocking=False):
            return
        try:
            if self.settle():
                self.window.hide()
                self._flush()
                self.closing = True
                self.window.destroy()
        finally:
            self.busy.release()

    def choose_folder(self) -> None:
        import webview

        picked = self.window.create_file_dialog(
            webview.FileDialog.FOLDER,
            directory=str(self.server.local_folder or self.server.app.folder))
        if picked:
            self.switch(Path(picked[0]))

    def pick_folder(self) -> None:
        """Called by the page; returns at once, since switching unloads it."""
        threading.Thread(target=self.choose_folder).start()

    def use_drive(self) -> None:
        """Called by the page, like :meth:`pick_folder`."""
        threading.Thread(target=self.switch, args=(None,)).start()

    def use_local(self) -> None:
        """Called by the page: back to the last local folder."""
        def back() -> None:
            folder, warning = self.server.local_folder, ""
            if folder is None or not folder.is_dir():
                folder, warning = library_folder(self.directory)
            if warning:
                _message(warning)
            self.switch(folder, remember=False)

        threading.Thread(target=back).start()

    def paint_title_bar(self, background: str, text: str) -> None:
        """Called by the page whenever its theme changes."""
        if sys.platform == "win32":
            _paint_title_bar(self.window.native.Handle.ToInt64(),
                             background, text)

    def set_fullscreen(self, on: bool) -> None:
        """Called by the page: WebView2's own full screen only fills the window."""
        if bool(on) != self.fullscreen:
            self.fullscreen = bool(on)
            self.window.toggle_fullscreen()

    def switch(self, folder: Optional[Path], remember: bool = True) -> None:
        """Open a local ``folder``, or Google Drive when it is ``None``."""
        if not self.busy.acquire(blocking=False):
            return
        try:
            current = self.server.app
            if folder is None:
                if not (self.server.drive and self.server.drive.connected):
                    _message("Connect Google Drive first.")
                    return
                app = self.server.drive_library()
                same = app is current
            else:
                app = EditorService(folder, load_config(self.config),
                                    config_path=self.config)
                same = (current.storage == app.storage
                        and app.folder == current.folder)
            if same or not self.settle():
                self.window.run_js(_THAW_JS)
                return
            self._flush()
            # Unload the old page first so it cannot save into the new folder.
            self.window.run_js(_SILENCE_JS)
            self.loaded = False
            self.window.load_url("about:blank")
            time.sleep(0.5)
            current.flush(10)  # PDFs of the last saves
            self.server.app = app
            if folder is None:
                write_state(self.directory, storage="drive")
            else:
                self.server.local_folder = app.folder
                chosen = {"folder": str(app.folder)} if remember else {}
                write_state(self.directory, storage="local", **chosen)
            self.window.load_url(f"http://{HOST}:{self.server.server_port}/#/home")
        except (OSError, ValueError) as exc:
            _message(f"Could not open that folder:\n{exc}")
        finally:
            self.busy.release()

    def on_shown(self) -> None:
        """Note the window, so that a second start can bring it forward."""
        if sys.platform == "win32":
            write_state(self.directory, pid=os.getpid(),
                        hwnd=self.window.native.Handle.ToInt64())

    def on_loaded(self) -> None:
        url = self.window.get_current_url() or ""
        self.loaded = url.startswith(f"http://{HOST}:")
        self.set_fullscreen(False)  # a reloaded page has forgotten it asked
        if self.loaded and sys.platform == "win32":
            _allow_downloads(self.window,
                             f"http://{HOST}:{self.server.server_port}")


def _run(folder: Optional[str], config: Optional[str]) -> int:
    try:
        import webview
    except ImportError:
        raise DesktopError(
            "The desktop app needs pywebview. Install it with:\n"
            '    pip install "chordc[desktop]"') from None

    directory = config_dir()
    brought = []

    def shown_elsewhere() -> bool:
        if bring_forward(directory):
            brought.append(True)
        return bool(brought)

    lock = single_instance(directory, give_up=shown_elsewhere)
    if lock is None:
        if brought:
            return 0
        raise DesktopError("chordc is already running.")
    try:
        write_state(directory, hwnd=None)  # left over from the last run
        require_webview2()
        if folder:
            chosen, warning = Path(folder), ""
        else:
            chosen, warning = library_folder(directory)
        server = create_server(folder=str(chosen), host=HOST,
                               port=stable_port(directory), config=config,
                               app_data=directory,
                               use_drive=not folder and opens_drive(directory))
        if server.app.storage == "drive":
            warning = ""
        if warning:
            _message(warning)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            desktop = Desktop(server, directory, config)
            window = desktop.window = webview.create_window(
                TITLE, f"http://{HOST}:{server.server_port}/",
                width=1280, height=820, min_size=(640, 480),
                text_select=True)
            window.events.shown += desktop.on_shown
            window.events.loaded += desktop.on_loaded
            window.events.closing += desktop.on_closing
            window.expose(desktop.pick_folder, desktop.use_drive,
                          desktop.use_local, desktop.paint_title_bar,
                          desktop.set_fullscreen)
            webview.settings["ALLOW_DOWNLOADS"] = True
            webview.start(private_mode=False,
                          storage_path=str(directory / "webview"))
        finally:
            server.shutdown()
            server.server_close()
    finally:
        lock.close()
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="chordc app", description="Open the editor in its own window.")
    parser.add_argument("--folder", default=None, metavar="DIR",
                        help="chart folder for this run (default: the last "
                             "one chosen, else Documents/chordc)")
    parser.add_argument("--config", default=None, metavar="FILE",
                        help="YAML configuration file")
    args = parser.parse_args(argv)

    # A windowed executable has no console; the server still logs errors.
    windowed = sys.stderr is None
    if windowed:
        directory = config_dir()
        directory.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(directory / "chordc.log", "w",
                                       encoding="utf-8", buffering=1)
    try:
        return _run(args.folder, args.config)
    except Exception as exc:
        if windowed:
            _message(str(exc))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 1
