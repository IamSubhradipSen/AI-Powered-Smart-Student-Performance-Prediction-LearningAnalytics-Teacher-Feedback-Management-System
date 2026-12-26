import shutil
import sqlite3

from src.database import migrations
from tests.conftest import PHASE1_DB as DEFAULT_DB_PATH


def _counts(path):
    c = sqlite3.connect(path)
    out = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
           for t in ("students", "teachers", "users")}
    c.close()
    return out


def test_migration_adds_columns_and_keeps_all_data(tmp_path):
    target = tmp_path / "m.db"
    shutil.copy2(DEFAULT_DB_PATH, target)
    before = _counts(target)
    assert migrations.migrate(target, make_backup=False) == ["001_auth_columns", "002_features_schema", "003_demo_data", "004_curriculum", "005_knowledge_base"]
    after = _counts(target)
    assert before == after  # people and accounts untouched (curriculum-dependent data is rebuilt on purpose)
    c = sqlite3.connect(target)
    cols = {r[1] for r in c.execute("PRAGMA table_info(users)")}
    assert {name for name, _ in migrations.USER_AUTH_COLUMNS} <= cols
    # legacy hashes untouched
    assert c.execute("SELECT COUNT(*) FROM users WHERE password_salt IS NOT NULL").fetchone()[0] == 0
    c.close()


def test_migration_is_idempotent(tmp_path):
    target = tmp_path / "m.db"
    shutil.copy2(DEFAULT_DB_PATH, target)
    migrations.migrate(target, make_backup=False)
    assert migrations.migrate(target, make_backup=False) == []


def test_backup_is_created(tmp_path, monkeypatch):
    target = tmp_path / "m.db"
    shutil.copy2(DEFAULT_DB_PATH, target)
    monkeypatch.setattr(migrations, "PROJECT_ROOT", tmp_path)
    migrations.migrate(target, make_backup=True)
    backups = list((tmp_path / "data" / "backups").glob("m_*.db"))
    assert len(backups) == 1
    c = sqlite3.connect(backups[0])  # backup is the pre-migration copy
    assert "password_salt" not in {r[1] for r in c.execute("PRAGMA table_info(users)")}
    c.close()
