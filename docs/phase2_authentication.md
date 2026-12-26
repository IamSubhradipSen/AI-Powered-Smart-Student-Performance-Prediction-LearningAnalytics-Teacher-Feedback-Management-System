# Phase 2: authentication and role-based access

## How passwords are stored now
* Phase 1 accounts (legacy): `password_salt` is NULL. Salt = `user_id`, 120,000 iterations of PBKDF2-HMAC-SHA256.
* On the first successful login, the hash is silently replaced with a random 16-byte salt and 600,000 iterations (`password_salt`, `password_iterations`). No plaintext is needed and nobody has to reset anything.
* New or changed passwords always use the current scheme. Hashes and salts are never shown in the UI, audit log or session.

## Rules enforced
* Same error for unknown user and wrong password; typed usernames of unknown accounts are never logged.
* 5 failed attempts lock the account for 15 minutes.
* Inactive account, inactive linked student or inactive linked teacher cannot sign in; deactivating mid-session signs the person out on their next click.
* Idle session timeout: 30 minutes (`SPS_SESSION_TIMEOUT_MINUTES`).
* Password policy: 8-128 characters with upper, lower, digit and special character; must not contain the username; must differ from the old one.
* Audit log entries: login_success, login_failed, account_locked, login_blocked_locked, login_denied_inactive, password_hash_upgraded, password_changed, password_change_failed, logout, session_timeout.

## Data access (src/authentication/access.py)
* Student: only their own record.
* Teacher: a student is visible if the teacher has a teaching assignment for the student's section and the student is enrolled in that subject (assumption, documented in code). Feedback may only be submitted for a subject the teacher teaches to that student's section.
* Admin: all students; admins do not author teacher feedback.

## Commands (Windows PowerShell, from the project folder)
```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m src.database.migrations     # backs up the DB, then adds the login columns
python -m pytest
streamlit run app/Home.py
```
