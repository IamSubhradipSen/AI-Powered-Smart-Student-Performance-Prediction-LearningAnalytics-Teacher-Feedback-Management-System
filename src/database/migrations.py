"""Additive, idempotent database migrations.

Run from the project root:

    python -m src.database.migrations            # migrate the default DB
    python -m src.database.migrations path\\to.db

Before changing anything a timestamped backup copy is written to
``data/backups/``. Migrations only ADD columns/tables; no data is deleted or
rewritten, so existing password hashes keep working.
"""
from __future__ import annotations

import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from src.database.connection import PROJECT_ROOT, get_db_path

# (column name, DDL type/default) added to ``users`` by migration 001.
USER_AUTH_COLUMNS: list[tuple[str, str]] = [
    ("password_salt", "TEXT"),                       # NULL => legacy scheme (salt = user_id)
    ("password_iterations", "INTEGER"),              # NULL => legacy 120000
    ("password_changed_at", "TEXT"),
    ("must_change_password", "INTEGER DEFAULT 0"),
    ("failed_attempts", "INTEGER DEFAULT 0"),
    ("locked_until", "TEXT"),
    ("last_login_at", "TEXT"),
]


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _m001_auth_columns(conn: sqlite3.Connection) -> None:
    existing = _columns(conn, "users")
    for name, ddl in USER_AUTH_COLUMNS:
        if name not in existing:
            conn.execute(f"ALTER TABLE users ADD COLUMN {name} {ddl}")  # fixed identifiers, no user input


from src.database.curriculum_build import m004_curriculum  # noqa: E402
from src.rag.store import ensure_tables as _kb_tables, rebuild_builtin as _kb_rebuild  # noqa: E402
from src.database.migrations_v2 import m002_features_schema, m003_demo_data  # noqa: E402

def _m005_knowledge_base(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    _kb_tables(conn)
    _kb_rebuild(conn, None)


MIGRATIONS = [
    ("001_auth_columns", _m001_auth_columns),
    ("002_features_schema", m002_features_schema),
    ("003_demo_data", m003_demo_data),
    ("004_curriculum", m004_curriculum),
    ("005_knowledge_base", _m005_knowledge_base),
]


def pending(conn: sqlite3.Connection) -> list[str]:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations("
        "name TEXT PRIMARY KEY, applied_at TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
    return [name for name, _ in MIGRATIONS if name not in done]


def backup_database(db_path: Path) -> Path:
    backup_dir = PROJECT_ROOT / "data" / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = backup_dir / f"{db_path.stem}_{stamp}.db"
    shutil.copy2(db_path, target)
    return target


def migrate(db_path: str | Path | None = None, make_backup: bool = True) -> list[str]:
    """Apply pending migrations. Returns the names applied."""
    path = Path(db_path) if db_path else get_db_path()
    if not path.exists():
        raise FileNotFoundError(f"Database not found: {path}")
    conn = sqlite3.connect(path)
    try:
        todo = pending(conn)
        if not todo:
            return []
        conn.commit()
        if make_backup:
            print(f"Backup written to {backup_database(path)}")
        for name, func in MIGRATIONS:
            if name in todo:
                func(conn)
                conn.execute("INSERT INTO schema_migrations(name) VALUES (?)", (name,))
        conn.commit()
        return todo
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else None
    applied = migrate(target)
    print("Applied:", ", ".join(applied) if applied else "nothing to do (already up to date)")
