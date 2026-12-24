"""Build the desktop app with PyInstaller (run on the target platform).

    pip install ".[desktop]" pyinstaller
    python scripts/build_desktop.py [--out DIR]

The result is ``DIR/dist/chordc/`` (default ``DIR``: the repository, whose
``build/`` and ``dist/`` are ignored by git).
"""

from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT)
    out = parser.parse_args().out.resolve()
    work = out / "build"
    work.mkdir(parents=True, exist_ok=True)
    entry = work / "chordc_app.py"
    entry.write_text("from chordc.desktop import main\n"
                     "raise SystemExit(main())\n", "utf-8")
    data = [f"--add-data={ROOT / part}{os.pathsep}{part}"
            for part in ("chordc/fonts_data", "chordc/web/static")]
    PyInstaller.__main__.run([
        str(entry), "--name=chordc", "--windowed", "--noconfirm", "--clean",
        f"--icon={ROOT / 'scripts' / 'chordc.ico'}",
        f"--paths={ROOT}", f"--distpath={out / 'dist'}",
        f"--workpath={work}", f"--specpath={work}", *data,
    ])
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.txt"):
        shutil.copy(ROOT / name, out / "dist" / "chordc")


if __name__ == "__main__":
    main()
