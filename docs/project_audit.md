# Project audit (taken before Phase 2, from the uploaded zip)

## What exists and works
| Area | Status |
|---|---|
| SQLite demo DB (16 tables) | Complete and consistent. `PRAGMA integrity_check` = ok, `foreign_key_check` = clean. |
| Counts | 100 students, 10 teachers, 111 users (100 + 10 + 1 admin), 40 subjects, 80 teaching assignments, 4,000 enrollments/attendance/subject results, 200 assessment components, 20,000 assessment scores, 800 semester results, 33 feedback + 60 feedback items |
| Marks maths | For all 4,000 results: total = internal + 0.4 x final exam; internal total = sum of component scores; every subject's components sum to 60 |
| SGPA | Matches the grade points for all 800 semester rows (every subject is 3 credits, so credit-weighted = simple mean) |
| Teacher feedback data | Every feedback row was written by a teacher assigned to that student's section and subject |

## What is NOT built (before Phase 2)
All 29 files in `app/` were 0 bytes except `permissions.py` (a role -> permission-name map, no object-level checks).
All `src/*` packages were empty `__init__.py` except `password.py`. The 4 notebooks have 0 cells. `tests/`, `models/`, `docs/` were empty.

## Bugs and risks found
1. **Login would have failed for every account.** `verify_password` defaulted to 260,000 iterations; the real hashes use 120,000 with the salt = the account's `user_id` (no salt column exists). Fixed in Phase 2.
2. The Phase 1 hashing scheme is weak: salt is predictable (`user_id`), 120k iterations. Fixed by upgrade-on-login to a random 16-byte salt and 600k iterations.
3. All 111 demo accounts use one password per role, published in the README. Fine for local demo only.
4. `database/schema.sql` / DB have no salt, lockout, last-login or must-change-password columns (added by migration 001).
5. Feedback keyword table does not match the specification: missing "Always coming late", "Good classroom participation", "Consistent academic effort"; "Needs improvement in class participation" is categorised `positive`. The 33 sample feedback rows use only the 6 negative keywords and one boilerplate comment. No unique constraint prevents duplicate feedback.
6. Attendance is a single snapshot per student-subject (no time series), so "attendance trends" cannot be drawn yet. 1,500 rows are dated after today (up to 2027-12-30).
7. Timeline inconsistency: all 100 students were admitted in 2024 but each has 8 completed semesters. Students have no `current_semester` or `department` column. For ML this means "future" results already exist; define an as-of semester before Phase 7 to avoid leakage.
8. `credits_earned` is always 15, even for semesters containing an F grade. Credit/grade rules are baked into the generated data; there is no configuration table (required by the specification).
9. Assessment template (A/B/C) is not stored; it can only be inferred from component names. All components are weighted 10 marks each.
10. Repo hygiene: `.venv/` (728 MB) is inside the project, there is no `.gitignore`, `pyvenv.cfg` contains your Windows username/path, and `.github/modernize/` holds telemetry hook scripts from a VS Code extension that the project does not need. Do not push these to GitHub.
11. `requirements.txt` is unpinned and lacked pytest and shap. `sqlalchemy` is listed but unused so far. Your venv is Python 3.14.6; check that `pip install shap` works there before Phase 8.
12. `validate_database.py` only counts rows and checks the 60-mark totals.

## Recommended architecture (kept simple for a beginner)
`app/` = Streamlit UI only. `src/database` = connections, migrations, audit. `src/authentication` = hashing, login service, access control. `src/analytics`, `src/ml`, `src/llm`, `src/agents`, `src/reports` = business logic with no Streamlit imports so it can be unit-tested. Every UI page calls `auth.require_role(...)` first, and every data query goes through `access.require_student_access(...)`.
