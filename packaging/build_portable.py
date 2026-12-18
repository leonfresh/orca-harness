"""Build the portable Windows package for Orca Harness.

The app is stdlib-only, so the package ships the official Python embeddable
runtime next to the source. Testers unzip it and double-click the launcher;
they still need Codex, a Codex profile and a local Qwen endpoint.

    python packaging/build_portable.py

Output:
    dist/Orca-Harness-win64/        unpacked build
    dist/Orca-Harness-win64.zip     what you upload
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
CACHE = ROOT / "packaging" / "cache"
BUILD = DIST / "Orca-Harness-win64"
PY_VER = "3.12.10"
PY_URL = f"https://www.python.org/ftp/python/{PY_VER}/python-{PY_VER}-embed-amd64.zip"

APP_FILES = [
    "server.py",
    "builder_run.py",
    "savings.py",
    "workflows.py",
    "mimo_tts.py",
    "builder-run.cmd",
    "brand.css",
    "logo.svg",
    "favicon.svg",
    "orca.ico",
    "README.md",
]
APP_DIRS = ["static", "docs/images", "workflows"]

LAUNCHER = r"""@echo off
setlocal
cd /d "%~dp0"
echo Starting Orca Harness on http://127.0.0.1:4340 ...
start "Orca Harness" /min "%~dp0python.exe" "%~dp0server.py" --port 4340 %*
timeout /t 2 /nobreak >nul
start "" "http://127.0.0.1:4340/"
endlocal
"""

FIRST_RUN = """Orca Harness - portable Windows build
=========================================

1. Double-click "Orca Harness.cmd".
2. Your browser opens http://127.0.0.1:4340 and the setup wizard runs.
3. Pick your Codex profile and local model; it saves them for next time.
4. Set the workspace folder in the top bar, then run a job.

You still need:
- Codex CLI installed and signed in.
- A Codex profile for the director (default: hyper-gpt).
- A local Qwen endpoint the profile can reach (default: port 8097).

Python is included. You do not need to install it.
The minimized "Orca Harness" console window is the server log; restore it
if something fails, and close it to stop the server.
"""


def download_runtime() -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / Path(PY_URL).name
    if target.exists() and target.stat().st_size > 5_000_000:
        return target
    print(f"downloading {PY_URL}")
    urllib.request.urlretrieve(PY_URL, target)
    return target


def _rmtree(path: Path) -> None:
    def onerror(func, target, _exc):
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except Exception:
            pass
    shutil.rmtree(path, onerror=onerror)


def build() -> Path:
    runtime = download_runtime()
    if BUILD.exists():
        _rmtree(BUILD)
    BUILD.mkdir(parents=True)
    with zipfile.ZipFile(runtime) as zf:
        zf.extractall(BUILD)

    for name in APP_FILES:
        source = ROOT / name
        if not source.exists():
            raise SystemExit(f"missing app file: {name}")
        shutil.copy2(source, BUILD / name)
    for name in APP_DIRS:
        source = ROOT / name
        if not source.exists():
            raise SystemExit(f"missing app folder: {name}")
        shutil.copytree(source, BUILD / name)

    (BUILD / "Orca Harness.cmd").write_text(LAUNCHER, encoding="ascii")
    (BUILD / "README-FIRST.txt").write_text(FIRST_RUN, encoding="utf-8")
    ini = BUILD / "desktop.ini"
    ini.write_text("[.ShellClassInfo]\nIconResource=orca.ico,0\n", encoding="utf-8")
    subprocess.run(["attrib", "+s", "+h", str(ini)], capture_output=True)
    subprocess.run(["attrib", "+r", str(BUILD)], capture_output=True)

    archive = shutil.make_archive(str(DIST / "Orca-Harness-win64"), "zip", BUILD)
    return Path(archive)


if __name__ == "__main__":
    out = build()
    size = out.stat().st_size / (1024 * 1024)
    print(f"built {out} ({size:.1f} MB)")
    print(f"unpacked {BUILD}")
    sys.exit(0)
