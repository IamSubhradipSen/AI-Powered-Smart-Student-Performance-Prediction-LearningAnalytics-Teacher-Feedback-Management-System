"""Database backups and restore (plain file copies of the SQLite database)."""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from src.authentication.access import AccessDeniedError
from src.authentication.service import AuthUser
from src.database.audit import record_audit
from src.database.connection import PROJECT_ROOT, get_db_path

BACKUP_DIR = PROJECT_ROOT / "data" / "backups"
PRISTINE_DB = PROJECT_ROOT / "data" / "synthetic" / "pristine" / "student_performance_demo.db"


def _admin(user: AuthUser) -> None:
    if user.role != "admin":
        raise AccessDeniedError("Administrators only.")


def create_backup(user: AuthUser, label: str = "manual", db_path: Path | None = None, backup_dir: Path | None = None) -> Path:
    _admin(user)
    src = Path(db_path or get_db_path())
    out_dir = Path(backup_dir or BACKUP_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    safe = "".join(ch for ch in label if ch.isalnum() or ch in "-_")[:20] or "manual"
    target = out_dir / f"{src.stem}_{datetime.now():%Y%m%d_%H%M%S}_{safe}.db"
    with sqlite3.connect(src) as source, sqlite3.connect(target) as dest:  # consistent online copy
        source.backup(dest)
    _log(user, "database_backup_created", target.name, src)
    return target


def list_backups(backup_dir: Path | None = None) -> list[Path]:
    d = Path(backup_dir or BACKUP_DIR)
    return sorted(d.glob("*.db"), reverse=True) if d.exists() else []


def restore_backup(user: AuthUser, backup: Path, db_path: Path | None = None, backup_dir: Path | None = None) -> None:
    """Replace the live database with a backup (a safety backup of the current DB is taken first)."""
    _admin(user)
    dst = Path(db_path or get_db_path())
    backup = Path(backup)
    if not backup.exists() or backup.suffix != ".db":
        raise FileNotFoundError("Backup file not found.")
    with sqlite3.connect(backup) as c:  # refuse files that are not our database
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='users'").fetchone() is None:
            raise ValueError("This file is not a valid application database.")
    create_backup(user, "before-restore", dst, backup_dir)
    shutil.copy2(backup, dst)
    _log(user, "database_restored", backup.name, dst)


def _log(user: AuthUser, action: str, entity: str, db_path: Path) -> None:
    try:
        with sqlite3.connect(db_path) as c:
            record_audit(c, user.user_id, action, "database", entity)
    except sqlite3.Error:
        pass
