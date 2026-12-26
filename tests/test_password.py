import sqlite3

from src.authentication import password as pw
from tests.conftest import PHASE1_DB as DEFAULT_DB_PATH


def test_hash_uses_random_unique_salt():
    a, b = pw.hash_password("Abcdef@123"), pw.hash_password("Abcdef@123")
    assert a.salt != b.salt and a.hash != b.hash
    assert len(a.salt) == 32 and len(a.hash) == 64


def test_verify_roundtrip_and_rejections():
    rec = pw.hash_password("Abcdef@123")
    assert pw.verify_password("Abcdef@123", rec.hash, rec.salt, rec.iterations)
    assert not pw.verify_password("abcdef@123", rec.hash, rec.salt, rec.iterations)
    assert not pw.verify_password("", rec.hash, rec.salt, rec.iterations)
    assert not pw.verify_password("x" * 500, rec.hash, rec.salt, rec.iterations)
    assert not pw.verify_password(None, rec.hash, rec.salt, rec.iterations)  # type: ignore[arg-type]
    assert not pw.verify_password("Abcdef@123", rec.hash, "", rec.iterations)


def test_phase1_demo_hashes_verify_with_legacy_scheme():
    c = sqlite3.connect(DEFAULT_DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)
    uid, h = c.execute("SELECT user_id, password_hash FROM users WHERE username='student001'").fetchone()
    c.close()
    assert pw.verify_legacy_password("Student@123", h, uid)
    assert not pw.verify_legacy_password("Student@124", h, uid)


def test_strength_policy():
    assert pw.validate_password_strength("Good#Pass1", "bob") == []
    assert pw.validate_password_strength("short1A!")  == []           # 8 chars is allowed
    assert pw.validate_password_strength("sh0rt!")                     # too short
    assert pw.validate_password_strength("alllowercase1!")             # no upper
    assert pw.validate_password_strength("ALLUPPERCASE1!")             # no lower
    assert pw.validate_password_strength("NoDigits!!Here")             # no digit
    assert pw.validate_password_strength("NoSpecial12345")             # no special
    assert pw.validate_password_strength("Bob@12345", "bob")           # contains username
    assert pw.validate_password_strength("A1!a" * 40)                  # too long
