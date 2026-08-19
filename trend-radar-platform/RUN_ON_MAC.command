#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "Python 3.11+ is required. Install it with: brew install python@3.12"
  read -r -p "Press Enter to close..."
  exit 1
fi
if [ ! -d .venv ]; then "$PYTHON_BIN" -m venv .venv; fi
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
mkdir -p .data
( sleep 2; open "http://127.0.0.1:8080" ) &
exec trend-radar serve --host 127.0.0.1 --port 8080
