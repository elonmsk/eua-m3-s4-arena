#!/bin/bash
# Double-click to start Agent Arena on macOS.
cd "$(dirname "$0")" || exit 1

fail() { echo; echo "ERROR: $1"; read -r -p "Press Enter to close..."; exit 1; }

PY=$(command -v python3) || fail "Python 3 is not installed. Get it from https://www.python.org/downloads/"
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 9))' || fail "Python 3.9 or newer is required."

[ -x .venv/bin/python ] || "$PY" -m venv .venv || fail "Could not create the virtual environment."
echo "Installing requirements (first launch only takes a minute)..."
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt || fail "Installation failed. Check your internet connection."

echo "Agent Arena runs on http://127.0.0.1:8000  (keep this window open, Ctrl+C to stop)"
ARENA_OPEN_BROWSER=http://127.0.0.1:8000 .venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000 \
  || fail "The server stopped. Is port 8000 already used?"
