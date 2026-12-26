"""App settings. Secrets and overrides come from environment variables / .env."""
from __future__ import annotations

import os

try:  # python-dotenv is in requirements.txt; tolerate its absence
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

APP_TITLE = "Smart Student Performance & Learning Analytics"
SESSION_TIMEOUT_MINUTES = int(os.environ.get("SPS_SESSION_TIMEOUT_MINUTES", "30"))

ROLE_LABELS = {"student": "Student", "teacher": "Teacher", "admin": "Administrator"}
