@echo off
rem One-click launcher for Windows: creates .venv on first run, then starts the app on 127.0.0.1.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment ^(first run only^)...
  python -m venv .venv || (echo Python 3.11+ is required: https://www.python.org/downloads/ & pause & exit /b 1)
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || (pause & exit /b 1)
)
set PYTHONUTF8=1
".venv\Scripts\python.exe" app\launcher.py
pause
