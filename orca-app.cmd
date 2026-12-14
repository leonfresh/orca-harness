@echo off
rem Opens Orca Harness in its own desktop window (pywebview + WebView2).
cd /d "%~dp0"
start "" pythonw "%~dp0orca_desktop.py" %*
