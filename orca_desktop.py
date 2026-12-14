"""Orca Harness desktop window (pywebview).

Starts the local Orca Harness server, waits for it, then shows the UI in a
native WebView2 window. Closing the window stops the server it started.

Usage:
    pythonw orca_desktop.py [--port 4340] [--dir PATH] [--profile NAME]
"""
from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
APP_NAME = "Orca Harness"
DEFAULT_PORT = 4340


def _log_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "OrcaHarness")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "desktop.log")


def _answers(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1.5) as r:
            body = r.read(4096).decode("utf-8", "replace")
            return r.status == 200 and "orca" in body.lower()
    except Exception:
        return False


def _free_port(start: int) -> int:
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise SystemExit("Orca Harness: no free port in 4340-4389")


def _wait(port: int, timeout: float = 30.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if _answers(port):
            return True
        time.sleep(0.25)
    return False


def _set_window_icon(icon: str, title: str = APP_NAME, timeout: float = 20.0) -> None:
    """Give the Win32 window the Orca icon; pywebview ignores `icon` on Windows."""
    if os.name != "nt" or not os.path.isfile(icon):
        return
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND,
                                                       wintypes.LPARAM), wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                  ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                    wintypes.WPARAM, wintypes.LPARAM]
    user32.SendMessageW.restype = wintypes.LPARAM

    IMAGE_ICON, LR_LOADFROMFILE, LR_DEFAULTSIZE = 1, 0x10, 0x40
    WM_SETICON, ICON_SMALL, ICON_BIG, ICON_SMALL2 = 0x80, 0, 1, 2
    GCLP_HICON, GCLP_HICONSM = -14, -34
    user32.SetClassLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    user32.SetClassLongPtrW.restype = ctypes.c_void_p
    my_pid = os.getpid()

    def own_windows() -> list[int]:
        found: list[int] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def visit(hwnd, _lparam):
            wpid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
            if wpid.value == my_pid and user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length:
                    found.append(hwnd)
            return True

        user32.EnumWindows(visit, 0)
        return found

    def title_of(hwnd: int) -> str:
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value

    hwnd, end = 0, time.time() + timeout
    while time.time() < end and not hwnd:
        windows = own_windows()
        hwnd = next((w for w in windows if title_of(w) == title), 0)
        if not hwnd and windows:
            hwnd = windows[0]
        if not hwnd:
            time.sleep(0.2)
    if not hwnd:
        return
    for which in (ICON_BIG, ICON_SMALL, ICON_SMALL2):
        hicon = user32.LoadImageW(None, icon, IMAGE_ICON, 0, 0,
                                  LR_LOADFROMFILE | LR_DEFAULTSIZE)
        if hicon:
            user32.SendMessageW(hwnd, WM_SETICON, which, hicon)
            if which != ICON_SMALL2:
                user32.SetClassLongPtrW(hwnd, GCLP_HICON if which == ICON_BIG else GCLP_HICONSM,
                                       hicon)


def main() -> int:
    if os.name == "nt":
        # Own taskbar identity, so Windows shows the Orca icon and does not group it under Python.
        try:
            import ctypes
            from ctypes import wintypes
            shell32 = ctypes.windll.shell32
            shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [wintypes.LPCWSTR]
            shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
            shell32.SetCurrentProcessExplicitAppUserModelID("OrcaHarness.Desktop")
        except Exception:
            pass

    ap = argparse.ArgumentParser(description="Orca Harness desktop window")
    ap.add_argument("--port", type=int, default=0,
                    help="0 = reuse 4340 if it is Orca, else pick the next free port")
    ap.add_argument("--dir", default=None, help="initial workspace")
    ap.add_argument("--profile", default=None, help="Codex profile for the director")
    args = ap.parse_args()

    # Reuse a harness that is already up on 4340 instead of starting a second one.
    port = args.port or (DEFAULT_PORT if _answers(DEFAULT_PORT) else _free_port(DEFAULT_PORT))
    proc = None
    if not _answers(port):
        cmd = [sys.executable, os.path.join(HERE, "server.py"), "--port", str(port)]
        if args.dir:
            cmd += ["--dir", args.dir]
        if args.profile:
            cmd += ["--profile", args.profile]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        log = open(_log_path(), "a", encoding="utf-8", errors="replace")
        proc = subprocess.Popen(cmd, cwd=HERE, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=flags)
        if not _wait(port):
            if proc.poll() is None:
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                               capture_output=True)
            raise SystemExit(f"Orca Harness did not start; see {_log_path()}")

    import webview  # imported late so --help works without the GUI stack

    webview.create_window(APP_NAME, f"http://127.0.0.1:{port}/",
                          width=1480, height=920, min_size=(1000, 640),
                          text_select=True)
    threading.Thread(target=_set_window_icon,
                     args=(os.path.join(HERE, "orca.ico"),), daemon=True).start()
    try:
        webview.start()
    finally:
        if proc is not None and proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           capture_output=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
