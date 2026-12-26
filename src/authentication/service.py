"""Authentication service: login, lockout, password change, session user lookup.

Pure business logic (no Streamlit). Every function takes an open sqlite3
connection, uses parameterised SQL only, and writes to ``audit_log``.
Password hashes and salts never leave this module.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from src.authentication import password as pw
from src.database.audit import record_audit

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.@-]{1,64}$")
GENERIC_LOGIN_ERROR = "Invalid username or password."


class AuthError(Exception):
    """Base class. ``str(exc)`` is safe to show to the user."""


class AuthenticationError(AuthError):
    pass


class AccountLockedError(AuthError):
    pass


class PasswordPolicyError(AuthError):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__(" ".join(problems))


@dataclass(frozen=True)
class AuthUser:
    """The only user data kept in the session. Contains no hash or salt."""

    user_id: str
    username: str
    role: str
    display_name: str
    student_id: str | None = None
    teacher_id: str | None = None
    must_change_password: bool = False


_USER_QUERY = """
SELECT u.user_id, u.username, u.password_hash, u.password_salt, u.password_iterations,
       u.role, u.student_id, u.teacher_id, u.is_active,
       COALESCE(u.failed_attempts, 0) AS failed_attempts, u.locked_until, COALESCE(u.must_change_password, 0) AS must_change,
       s.is_active AS student_active, s.full_name AS student_name,
       t.is_active AS teacher_active, t.full_name AS teacher_name
FROM users u
LEFT JOIN students s ON s.student_id = u.student_id
LEFT JOIN teachers t ON t.teacher_id = u.teacher_id
"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _account_is_active(row: sqlite3.Row) -> bool:
    if not row["is_active"]:
        return False
    if row["role"] == "student" and not row["student_active"]:
        return False
    if row["role"] == "teacher" and not row["teacher_active"]:
        return False
    return True


def _to_auth_user(row: sqlite3.Row) -> AuthUser:
    name = row["student_name"] or row["teacher_name"] or ("Administrator" if row["role"] == "admin" else row["username"])
    return AuthUser(
        user_id=row["user_id"],
        username=row["username"],
        role=row["role"],
        display_name=name,
        student_id=row["student_id"],
        teacher_id=row["teacher_id"],
        must_change_password=bool(row["must_change"]),
    )


def _check_password(row: sqlite3.Row, candidate: str) -> bool:
    if row["password_salt"]:
        return pw.verify_password(candidate, row["password_hash"], row["password_salt"], row["password_iterations"] or 0)
    return pw.verify_legacy_password(candidate, row["password_hash"], row["user_id"])


def _store_password(conn: sqlite3.Connection, user_id: str, new_password: str, *, must_change: int = 0) -> None:
    rec = pw.hash_password(new_password)
    conn.execute(
        "UPDATE users SET password_hash = ?, password_salt = ?, password_iterations = ?,"
        " password_changed_at = ?, must_change_password = ? WHERE user_id = ?",
        (rec.hash, rec.salt, rec.iterations, _iso(_now()), must_change, user_id),
    )


def authenticate(conn: sqlite3.Connection, username: str, password: str) -> AuthUser:
    """Verify credentials and return the signed-in user, or raise ``AuthError``.

    * Unknown user and wrong password produce the same message.
    * 5 consecutive failures lock the account for 15 minutes.
    * Inactive accounts (user, or linked student/teacher) cannot sign in.
    * Legacy hashes are upgraded to a random-salt, 600k-iteration hash on success.
    """
    if (
        not isinstance(username, str)
        or not isinstance(password, str)
        or not USERNAME_PATTERN.match(username.strip())
        or not password
        or len(password) > pw.MAX_PASSWORD_LENGTH
    ):
        raise AuthenticationError(GENERIC_LOGIN_ERROR)
    username = username.strip()

    row = conn.execute(_USER_QUERY + " WHERE u.username = ?", (username,)).fetchone()
    if row is None:
        # Spend similar time as a real check, and never log the typed username
        # (people sometimes type their password into the username box).
        pw.verify_password(password, "0" * 64, "x" * 16, pw.LEGACY_ITERATIONS)
        record_audit(conn, None, "login_failed_unknown_user")
        conn.commit()
        raise AuthenticationError(GENERIC_LOGIN_ERROR)

    now = _now()
    attempts = row["failed_attempts"]
    if row["locked_until"]:
        if datetime.fromisoformat(row["locked_until"]) > now:
            record_audit(conn, row["user_id"], "login_blocked_locked", "user", row["user_id"])
            conn.commit()
            raise AccountLockedError("Too many failed attempts. Try again in a few minutes.")
        attempts = 0  # lock expired

    if not _check_password(row, password):
        attempts += 1
        locked_until = None
        if attempts >= MAX_FAILED_ATTEMPTS:
            locked_until = _iso(now + timedelta(minutes=LOCKOUT_MINUTES))
            attempts = 0
            record_audit(conn, row["user_id"], "account_locked", "user", row["user_id"])
        conn.execute(
            "UPDATE users SET failed_attempts = ?, locked_until = ? WHERE user_id = ?",
            (attempts, locked_until, row["user_id"]),
        )
        record_audit(conn, row["user_id"], "login_failed", "user", row["user_id"])
        conn.commit()
        raise AuthenticationError(GENERIC_LOGIN_ERROR)

    if not _account_is_active(row):
        record_audit(conn, row["user_id"], "login_denied_inactive", "user", row["user_id"])
        conn.commit()
        raise AuthenticationError("This account is inactive. Please contact an administrator.")

    conn.execute(
        "UPDATE users SET failed_attempts = 0, locked_until = NULL, last_login_at = ? WHERE user_id = ?",
        (_iso(now), row["user_id"]),
    )
    if not row["password_salt"] or (row["password_iterations"] or 0) < pw.default_iterations():
        _store_password(conn, row["user_id"], password, must_change=int(row["must_change"]))
        record_audit(conn, row["user_id"], "password_hash_upgraded", "user", row["user_id"])
    record_audit(conn, row["user_id"], "login_success", "user", row["user_id"])
    conn.commit()
    return _to_auth_user(row)


def load_active_user(conn: sqlite3.Connection, user_id: str) -> AuthUser | None:
    """Re-read a signed-in user so deactivation takes effect mid-session."""
    row = conn.execute(_USER_QUERY + " WHERE u.user_id = ?", (user_id,)).fetchone()
    if row is None or not _account_is_active(row):
        return None
    return _to_auth_user(row)


def record_logout(conn: sqlite3.Connection, user: AuthUser, reason: str = "logout") -> None:
    record_audit(conn, user.user_id, reason, "user", user.user_id)
    conn.commit()


def change_password(
    conn: sqlite3.Connection,
    user: AuthUser,
    current_password: str,
    new_password: str,
    confirm_password: str,
) -> None:
    """Change the signed-in user's own password. Raises ``AuthError`` on any problem."""
    row = conn.execute(_USER_QUERY + " WHERE u.user_id = ?", (user.user_id,)).fetchone()
    if row is None or not _account_is_active(row):
        raise AuthenticationError("Account not available.")
    if not isinstance(current_password, str) or not _check_password(row, current_password):
        record_audit(conn, user.user_id, "password_change_failed", "user", user.user_id)
        conn.commit()
        raise AuthenticationError("Current password is incorrect.")
    if new_password != confirm_password:
        raise PasswordPolicyError(["New password and confirmation do not match."])
    if new_password == current_password:
        raise PasswordPolicyError(["Choose a password different from the current one."])
    problems = pw.validate_password_strength(new_password, user.username)
    if problems:
        raise PasswordPolicyError(problems)
    _store_password(conn, user.user_id, new_password, must_change=0)
    record_audit(conn, user.user_id, "password_changed", "user", user.user_id)
    conn.commit()
