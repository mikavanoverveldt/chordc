"""Desktop shell behaviour that needs no window."""

from __future__ import annotations

import builtins
import socket
import sys

import pytest

from chordc import cli, desktop


@pytest.fixture
def documents(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop, "documents_dir", lambda: tmp_path / "Docs")
    return tmp_path / "Docs"


def test_default_library_is_created_and_choice_is_remembered(tmp_path,
                                                             documents):
    cfg = tmp_path / "cfg"
    assert desktop.library_folder(cfg) == (documents / "chordc", "")
    assert (documents / "chordc").is_dir()

    chosen = tmp_path / "OneDrive" / "charts"
    chosen.mkdir(parents=True)
    desktop.write_state(cfg, folder=str(chosen))
    assert desktop.library_folder(cfg) == (chosen, "")


def test_missing_library_warns_and_keeps_the_choice(tmp_path, documents):
    cfg = tmp_path / "cfg"
    desktop.write_state(cfg, folder=str(tmp_path / "unplugged"))
    folder, warning = desktop.library_folder(cfg)
    assert folder == documents / "chordc" and "unplugged" in warning
    assert desktop.read_state(cfg)["folder"] == str(tmp_path / "unplugged")


def test_port_is_chosen_once_and_never_silently_changed(tmp_path):
    port = desktop.stable_port(tmp_path)
    assert desktop.stable_port(tmp_path) == port
    with socket.socket() as other:
        other.bind((desktop.HOST, port))
        other.listen()
        assert not desktop.port_free(port)
        with pytest.raises(desktop.DesktopError, match="drafts"):
            desktop.stable_port(tmp_path)
    assert desktop.read_state(tmp_path)["port"] == port


def test_only_one_instance(tmp_path):
    first = desktop.single_instance(tmp_path)
    assert first is not None
    assert desktop.single_instance(tmp_path, wait=0) is None
    first.close()
    desktop.single_instance(tmp_path, wait=0).close()


def test_second_start_does_not_wait_for_an_open_window(tmp_path,
                                                       monkeypatch):
    first = desktop.single_instance(tmp_path)
    monkeypatch.setattr(desktop.time, "sleep",
                        lambda _: pytest.fail("waited"))
    assert desktop.single_instance(tmp_path, give_up=lambda: True) is None
    first.close()


@pytest.mark.parametrize("pid, title, visible, expected", [
    (42, "chordc", True, True),
    (7, "chordc", True, False),    # the handle now belongs to someone else
    (42, "Notepad", True, False),
    (42, "chordc", False, False),  # closing: window hidden, keep waiting
])
def test_only_our_own_visible_window_is_brought_forward(
        tmp_path, monkeypatch, pid, title, visible, expected):
    raised = []

    class User32:
        def GetWindowThreadProcessId(self, hwnd, out):
            out._obj.value = pid

        def GetWindowTextW(self, hwnd, buffer, size):
            buffer.value = title

        def IsWindowVisible(self, hwnd):
            return visible

        def IsIconic(self, hwnd):
            return True

        def ShowWindowAsync(self, hwnd, command):
            raised.append(command)

        def SetForegroundWindow(self, hwnd):
            raised.append(hwnd.value)
            return 1

    monkeypatch.setattr(desktop.sys, "platform", "win32")
    monkeypatch.setattr(desktop.ctypes, "windll",
                        type("Windll", (), {"user32": User32()}),
                        raising=False)
    assert not desktop.bring_forward(tmp_path)  # nothing noted yet
    desktop.write_state(tmp_path, pid=42, hwnd=1234)
    assert desktop.bring_forward(tmp_path) is expected
    assert raised == ([9, 1234] if expected else [])


def test_missing_webview2_is_explained_before_any_window(tmp_path,
                                                         monkeypatch, capsys):
    webview = pytest.importorskip("webview")
    import webview.guilib  # noqa: F401
    guilib = sys.modules["webview.guilib"]  # webview.guilib is shadowed

    monkeypatch.setattr(desktop.sys, "platform", "win32")
    monkeypatch.setattr(guilib, "initialize",
                        lambda *a: type("Gui", (), {"renderer": "mshtml"}))
    monkeypatch.setattr(webview, "create_window",
                        lambda *a, **k: pytest.fail("a window was opened"))
    monkeypatch.setenv("CHORDC_CONFIG_DIR", str(tmp_path / "cfg"))
    assert desktop.main(["--folder", str(tmp_path)]) == 1
    assert "microsoft-edge/webview2" in capsys.readouterr().err


class FakeWindow:
    def __init__(self, dirty):
        self.dirty, self.scripts = list(dirty), []

    def run_js(self, script):
        self.scripts.append(script)
        return self.dirty.pop(0) if script == desktop._DIRTY_JS else None


@pytest.mark.parametrize("dirty, answer, expected", [
    ([False], None, True),        # clean: just go
    ([True, False], None, True),  # autosave caught up
    ([True, True], True, True),   # user accepts the loss
    ([True, True], False, False),  # user stays
])
def test_unsaved_work_is_never_dropped_without_asking(
        tmp_path, monkeypatch, dirty, answer, expected):
    asked = []
    monkeypatch.setattr(desktop.time, "sleep", lambda _: None)
    monkeypatch.setattr(desktop, "_message",
                        lambda *a, **k: asked.append(a) or answer)
    server = desktop.create_server(folder=str(tmp_path), port=0)
    try:
        shell = desktop.Desktop(server, tmp_path)
        shell.window, shell.loaded = FakeWindow(dirty), True
        assert shell.settle() is expected
        assert bool(asked) is (answer is not None)
    finally:
        server.server_close()


def test_theme_colours_become_windows_colorrefs():
    assert desktop._colorref("#123456") == 0x563412
    assert desktop._colorref(" #fa0 ") == 0x00AAFF
    with pytest.raises(ValueError):
        desktop._colorref("")


def test_missing_pywebview_is_explained(monkeypatch, capsys):
    real = builtins.__import__

    def fake(name, *args, **kwargs):
        if name.startswith("webview"):
            raise ImportError(name)
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake)
    assert cli.main(["app"]) == 1
    assert 'pip install "chordc[desktop]"' in capsys.readouterr().err
