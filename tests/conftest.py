"""Shared fixtures. Tests run on a throw-away COPY of the demo database."""
from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest

from src.authentication import password as pw
from src.database.migrations import migrate

PHASE1_DB = Path(__file__).parent / "fixtures" / "phase1_original.db"
DEMO_PASSWORDS = {"student": "Student@123", "teacher": "Teacher@123", "admin": "Admin@123"}


@pytest.fixture(autouse=True)
def fast_hashing(monkeypatch):
    """New-password hashing uses 1,000 iterations in tests (production: 600,000)."""
    monkeypatch.setattr(pw, "DEFAULT_ITERATIONS", 1_000)


@pytest.fixture()
def db_path(tmp_path, monkeypatch) -> Path:
    target = tmp_path / "test.db"
    shutil.copy2(PHASE1_DB, target)
    migrate(target, make_backup=False)
    monkeypatch.setenv("SPS_DB_PATH", str(target))
    return target


@pytest.fixture()
def conn(db_path):
    c = sqlite3.connect(db_path)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    yield c
    c.close()


@pytest.fixture(scope="session")
def smoke_env(tmp_path_factory):
    """A migrated copy of the demo DB with quickly-trained models, shared by the UI smoke tests."""
    import os

    from src.ml import models as M
    root = tmp_path_factory.mktemp("smoke")
    target = root / "smoke.db"
    shutil.copy2(PHASE1_DB, target)
    migrate(target, make_backup=False)
    old_dir, old_env = M.MODELS_DIR, os.environ.get("SPS_DB_PATH")
    M.MODELS_DIR = root / "models"
    os.environ["SPS_DB_PATH"] = str(target)
    c = sqlite3.connect(target)
    c.row_factory = sqlite3.Row
    M.train_all(c, quick=True, directory=M.MODELS_DIR)
    c.close()
    yield target
    M.MODELS_DIR = old_dir
    if old_env is None:
        os.environ.pop("SPS_DB_PATH", None)
    else:
        os.environ["SPS_DB_PATH"] = old_env


@pytest.fixture()
def trained_db(smoke_env, tmp_path, monkeypatch):
    """Per-test copy of the migrated DB that already has trained models registered."""
    target = tmp_path / "trained.db"
    shutil.copy2(smoke_env, target)
    monkeypatch.setenv("SPS_DB_PATH", str(target))
    return target


@pytest.fixture()
def tconn(trained_db):
    c = sqlite3.connect(trained_db)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    yield c
    c.close()


def make_user(role: str, **kw):
    from src.authentication.service import AuthUser
    base = {"student": ("U_STU0001", "student001", "Priya Sharma", {"student_id": "STU0001"}),
            "teacher": ("U_TCH002", "teacher02", "Teacher 2", {"teacher_id": "TCH002"}),
            "admin": ("U_ADMIN", "admin", "Administrator", {})}[role]
    return AuthUser(base[0], base[1], role, base[2], **{**base[3], **kw})
