#!/usr/bin/env bash
# macOS / Linux setup (Windows users: use setup.bat)
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip >/dev/null
python -m pip install -r requirements.txt || python -m pip install -r requirements-core.txt
python setup_project.py
