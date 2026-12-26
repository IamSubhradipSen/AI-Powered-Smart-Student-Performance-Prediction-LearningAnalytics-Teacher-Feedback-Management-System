"""Audit trail writer (table ``audit_log``)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record_audit(
    conn: sqlite3.Connection,
    actor_user_id: str | None,
    action: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Append one audit row. Never put passwords or hashes in ``details``.

    Non-user actors (e.g. "system" for automatic model training) are stored in ``details`` instead of the
    foreign-keyed ``actor_user_id`` column.
    """
    if actor_user_id is not None and conn.execute("SELECT 1 FROM users WHERE user_id = ?", (actor_user_id,)).fetchone() is None:
        details = {**(details or {}), "actor": actor_user_id}
        actor_user_id = None
    conn.execute(
        "INSERT INTO audit_log(actor_user_id, action, entity_type, entity_id, details, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (
            actor_user_id,
            action,
            entity_type,
            entity_id,
            json.dumps(details, separators=(",", ":")) if details else None,
            utc_now_iso(),
        ),
    )
