#!/bin/sh
# Prepare the database and ML models (fast when already done), then start the app.
set -e
cd "$(dirname "$0")/.."
python setup_project.py
exec "$@"
