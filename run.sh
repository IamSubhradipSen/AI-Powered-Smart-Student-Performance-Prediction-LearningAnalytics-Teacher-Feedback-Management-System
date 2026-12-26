#!/usr/bin/env bash
cd "$(dirname "$0")"
[ -d .venv ] || ./setup.sh
. .venv/bin/activate
python -m streamlit run app/Home.py
