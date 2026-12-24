"""Local, browser-based editor for chordc (``chordc serve``).

The package is intentionally dependency-free: a small ``http.server`` wrapper
serves the static UI and exposes JSON endpoints that call the same compile
pipeline as the CLI.
"""

from __future__ import annotations

__all__ = ["EditorService", "create_server", "run"]


def __getattr__(name: str):
    # Lazy: the browser build imports this package but never the HTTP server.
    if name in __all__:
        from . import app
        return getattr(app, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
