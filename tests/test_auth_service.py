from datetime import datetime, timedelta, timezone

import pytest

from src.authentication import service
from src.authentication.service import (
    AccountLockedError, AuthenticationError, PasswordPolicyError, authenticate, change_password,
    load_active_user,
)
from tests.conftest import DEMO_PASSWORDS


@pytest.mark.parametrize("username,role", [("student001", "student"), ("teacher01", "teacher"), ("admin", "admin")])
def test_demo_accounts_can_log_in(conn, username, role):
    user = authenticate(conn, username, DEMO_PASSWORDS[role])
    assert user.role == role and user.username == username
    assert not hasattr(user, "password_hash")
    assert "hash" not in repr(user).lower()


def test_student_and_teacher_are_linked_to_records(conn):
    s = authenticate(conn, "student001", DEMO_PASSWORDS["student"])
    t = authenticate(conn, "teacher01", DEMO_PASSWORDS["teacher"])
    assert s.student_id == "STU0001" and s.teacher_id is None and s.display_name == "Priya Sharma"
    assert t.teacher_id and t.student_id is None


def test_legacy_hash_is_upgraded_to_random_salt(conn):
    authenticate(conn, "student001", DEMO_PASSWORDS["student"])
    row = conn.execute("SELECT password_salt, password_iterations, last_login_at FROM users WHERE username='student001'").fetchone()
    assert row["password_salt"] and len(row["password_salt"]) == 32
    assert row["password_iterations"] == 1_000  # patched test cost
    assert row["last_login_at"]
    # still works after the upgrade, and the old password scheme is no longer used
    assert authenticate(conn, "student001", DEMO_PASSWORDS["student"]).username == "student001"
    with pytest.raises(AuthenticationError):
        authenticate(conn, "student001", "Wrong@123")


def test_two_accounts_get_different_salts(conn):
    authenticate(conn, "student001", DEMO_PASSWORDS["student"])
    authenticate(conn, "student002", DEMO_PASSWORDS["student"])
    salts = [r[0] for r in conn.execute("SELECT password_salt FROM users WHERE username IN ('student001','student002')")]
    assert len(set(salts)) == 2


def test_wrong_password_and_unknown_user_look_identical(conn):
    with pytest.raises(AuthenticationError) as a:
        authenticate(conn, "student001", "Wrong@123")
    with pytest.raises(AuthenticationError) as b:
        authenticate(conn, "no_such_user", "Wrong@123")
    assert str(a.value) == str(b.value) == service.GENERIC_LOGIN_ERROR


@pytest.mark.parametrize("bad_user,bad_pw", [
    ("' OR '1'='1", "x"), ("admin'--", "x"), ("admin", "' OR '1'='1"),
    ("", "x"), ("admin", ""), ("a" * 200, "x"), (None, "x"), ("admin", None), ("adm in", "Admin@123"),
])
def test_injection_and_malformed_input_rejected(conn, bad_user, bad_pw):
    with pytest.raises(AuthenticationError):
        authenticate(conn, bad_user, bad_pw)  # type: ignore[arg-type]
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 111  # table intact


def test_lockout_after_five_failures_then_blocks_correct_password(conn):
    for _ in range(service.MAX_FAILED_ATTEMPTS):
        with pytest.raises(AuthenticationError):
            authenticate(conn, "student003", "Wrong@123")
    with pytest.raises(AccountLockedError):
        authenticate(conn, "student003", DEMO_PASSWORDS["student"])
    actions = [r[0] for r in conn.execute("SELECT action FROM audit_log")]
    assert "account_locked" in actions and "login_blocked_locked" in actions


def test_lock_expires(conn):
    for _ in range(service.MAX_FAILED_ATTEMPTS):
        with pytest.raises(AuthenticationError):
            authenticate(conn, "student003", "Wrong@123")
    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(timespec="seconds")
    conn.execute("UPDATE users SET locked_until=? WHERE username='student003'", (past,))
    conn.commit()
    assert authenticate(conn, "student003", DEMO_PASSWORDS["student"]).username == "student003"


def test_successful_login_resets_failure_counter(conn):
    for _ in range(3):
        with pytest.raises(AuthenticationError):
            authenticate(conn, "student004", "Wrong@123")
    authenticate(conn, "student004", DEMO_PASSWORDS["student"])
    assert conn.execute("SELECT failed_attempts FROM users WHERE username='student004'").fetchone()[0] == 0


def test_inactive_user_account_cannot_log_in(conn):
    conn.execute("UPDATE users SET is_active=0 WHERE username='student005'")
    conn.commit()
    with pytest.raises(AuthenticationError, match="inactive"):
        authenticate(conn, "student005", DEMO_PASSWORDS["student"])


def test_inactive_linked_student_or_teacher_cannot_log_in(conn):
    conn.execute("UPDATE students SET is_active=0 WHERE student_id='STU0006'")
    conn.execute("UPDATE teachers SET is_active=0 WHERE teacher_id=(SELECT teacher_id FROM users WHERE username='teacher02')")
    conn.commit()
    with pytest.raises(AuthenticationError, match="inactive"):
        authenticate(conn, "student006", DEMO_PASSWORDS["student"])
    with pytest.raises(AuthenticationError, match="inactive"):
        authenticate(conn, "teacher02", DEMO_PASSWORDS["teacher"])


def test_inactive_account_does_not_reveal_status_to_wrong_password(conn):
    conn.execute("UPDATE users SET is_active=0 WHERE username='student005'")
    conn.commit()
    with pytest.raises(AuthenticationError) as e:
        authenticate(conn, "student005", "Wrong@123")
    assert str(e.value) == service.GENERIC_LOGIN_ERROR


def test_session_reload_drops_deactivated_user(conn):
    user = authenticate(conn, "student007", DEMO_PASSWORDS["student"])
    assert load_active_user(conn, user.user_id) == user
    conn.execute("UPDATE users SET is_active=0 WHERE user_id=?", (user.user_id,))
    conn.commit()
    assert load_active_user(conn, user.user_id) is None
    assert load_active_user(conn, "NOPE") is None


def test_audit_log_has_no_secrets_or_typed_unknown_usernames(conn):
    authenticate(conn, "student001", DEMO_PASSWORDS["student"])
    with pytest.raises(AuthenticationError):
        authenticate(conn, "MyS3cret@Pass", "whatever")
    dump = " ".join(str(tuple(r)) for r in conn.execute("SELECT * FROM audit_log"))
    assert "MyS3cret" not in dump and "Student@123" not in dump
    assert "login_success" in dump and "login_failed_unknown_user" in dump


# ---- change password -------------------------------------------------------
def _login(conn, username="student008", role="student"):
    return authenticate(conn, username, DEMO_PASSWORDS[role])


def test_change_password_success_and_old_password_stops_working(conn):
    user = _login(conn)
    change_password(conn, user, DEMO_PASSWORDS["student"], "NewPass#2026", "NewPass#2026")
    assert authenticate(conn, "student008", "NewPass#2026").username == "student008"
    with pytest.raises(AuthenticationError):
        authenticate(conn, "student008", DEMO_PASSWORDS["student"])
    assert "password_changed" in [r[0] for r in conn.execute("SELECT action FROM audit_log")]


def test_change_password_wrong_current(conn):
    user = _login(conn)
    with pytest.raises(AuthenticationError, match="incorrect"):
        change_password(conn, user, "Nope@12345", "NewPass#2026", "NewPass#2026")
    assert authenticate(conn, "student008", DEMO_PASSWORDS["student"])  # unchanged


@pytest.mark.parametrize("new,confirm", [
    ("weak", "weak"), ("NewPass#2026", "NewPass#2027"), ("Student@123", "Student@123"), ("student008A!", "student008A!"),
])
def test_change_password_rejects_bad_new_password(conn, new, confirm):
    user = _login(conn)
    with pytest.raises(PasswordPolicyError):
        change_password(conn, user, DEMO_PASSWORDS["student"], new, confirm)


def test_change_password_for_deactivated_user_refused(conn):
    user = _login(conn)
    conn.execute("UPDATE users SET is_active=0 WHERE user_id=?", (user.user_id,))
    conn.commit()
    with pytest.raises(AuthenticationError):
        change_password(conn, user, DEMO_PASSWORDS["student"], "NewPass#2026", "NewPass#2026")
