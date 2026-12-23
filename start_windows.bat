@echo off
rem Double-click to start Agent Arena on Windows.
cd /d "%~dp0"

set PY=python
where py >nul 2>nul && set PY=py -3
%PY% -c "import sys; sys.exit(sys.version_info < (3, 9))" || goto nopython

if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if not exist ".venv\Scripts\python.exe" goto failed
echo Installing requirements (first launch only takes a minute)...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || goto failed

echo Agent Arena runs on http://127.0.0.1:8000  (keep this window open, Ctrl+C to stop)
set ARENA_OPEN_BROWSER=http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn app:app --host 127.0.0.1 --port 8000 || goto failed
goto :eof

:nopython
echo.
echo ERROR: Python 3.9 or newer is required. Install it from https://www.python.org/downloads/
echo Tick "Add python.exe to PATH" during the installation.
pause
exit /b 1

:failed
echo.
echo ERROR: Agent Arena could not start. Check your internet connection and that port 8000 is free.
pause
exit /b 1
