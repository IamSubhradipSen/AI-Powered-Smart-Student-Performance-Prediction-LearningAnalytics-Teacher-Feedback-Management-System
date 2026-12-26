"""Password hashing (PBKDF2-HMAC-SHA256) and password policy.

Two storage schemes exist in the database:

* LEGACY (the 111 demo accounts created in Phase 1): ``password_hash`` is the
  hex PBKDF2 digest, the salt is the account's ``user_id`` text and the
  iteration count is 120,000. There is no salt column for these rows.
* CURRENT (new / upgraded passwords): a random 16-byte salt stored in
  ``password_salt`` and the iteration count in ``password_iterations``.

Legacy hashes are upgraded to the current scheme automatically after a
successful login (see ``authentication.service.authenticate``).
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass

ALGORITHM = "pbkdf2_sha256"
DEFAULT_ITERATIONS = 600_000   # OWASP guidance for PBKDF2-HMAC-SHA256
LEGACY_ITERATIONS = 120_000    # verified against the Phase 1 demo database
MAX_PASSWORD_LENGTH = 128
MIN_PASSWORD_LENGTH = 8


@dataclass(frozen=True)
class PasswordRecord:
    hash: str
    salt: str
    iterations: int


def default_iterations() -> int:
    """Read at call time so tests can lower the cost."""
    return DEFAULT_ITERATIONS


def _pbkdf2_hex(password: str, salt: str, iterations: int) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations
    ).hex()


def hash_password(password: str, iterations: int | None = None) -> PasswordRecord:
    """Hash a new password with a fresh random per-user salt."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must be a non-empty string.")
    iters = iterations or default_iterations()
    salt = secrets.token_hex(16)
    return PasswordRecord(hash=_pbkdf2_hex(password, salt, iters), salt=salt, iterations=iters)


def verify_password(password: str, stored_hash: str, salt: str, iterations: int) -> bool:
    """Constant-time check of ``password`` against a stored PBKDF2 hash."""
    if not isinstance(password, str) or not stored_hash or not salt or iterations < 1:
        return False
    if len(password) > MAX_PASSWORD_LENGTH:
        return False
    calculated = _pbkdf2_hex(password, salt, iterations)
    return hmac.compare_digest(calculated.encode("ascii"), str(stored_hash).encode("ascii", "ignore"))


def verify_legacy_password(password: str, stored_hash: str, user_id: str) -> bool:
    """Verify a Phase 1 demo hash (salt = user_id, 120,000 iterations)."""
    return verify_password(password, stored_hash, user_id, LEGACY_ITERATIONS)


def validate_password_strength(password: str, username: str | None = None) -> list[str]:
    """Return a list of human-readable problems (empty list = acceptable)."""
    problems: list[str] = []
    if not isinstance(password, str):
        return ["Password must be text."]
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        problems.append(f"Use at most {MAX_PASSWORD_LENGTH} characters.")
    if not re.search(r"[a-z]", password):
        problems.append("Include a lowercase letter.")
    if not re.search(r"[A-Z]", password):
        problems.append("Include an uppercase letter.")
    if not re.search(r"\d", password):
        problems.append("Include a digit.")
    if not re.search(r"[^A-Za-z0-9]", password):
        problems.append("Include a special character (for example @ # ! $).")
    if username and username.lower() in password.lower():
        problems.append("Do not include your username in the password.")
    return problems
