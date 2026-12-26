# Testing

Run `run_tests.bat` or `python -m pytest -q` (first run takes a few minutes because it trains small models).

| File | Covers |
|---|---|
| test_password.py, test_auth_service.py | hashing, legacy hash upgrade, login, lockout, inactive accounts, SQL-injection inputs, password change, audit |
| test_access_control.py | student isolation, teacher section/subject permissions, admin access |
| test_migrations.py | additive migrations, data preserved, backups |
| test_grading_settings.py | total marks, grades, SGPA/CGPA (recomputation reproduces all stored values), risk thresholds, grade-scale validation |
| test_feedback.py | keywords, permanent storage, duplicate protection, permissions, visibility |
| test_marks.py | marks/attendance validation, all-or-nothing saves, recalculation, templates |
| test_admin_ops.py | account creation, forced password change, deactivation, resets, assignments, settings, backups |
| test_ml.py | leakage checks, metrics, versioning, persistence, prediction ranges, access control, SHAP + fallback, retraining |
| test_llm.py | provider selection, failures → demo fallback, validation, privacy of context, role rules |
| test_agents.py | permissions, input validation, audit trail, human approval, official records unchanged |
| test_reports_charts_plan.py | CSV/Excel/PDF, every chart, study plan |
| test_curriculum.py | credit limits per category, plan validity, prerequisites order, teacher teams, SGPA with real credits |
| test_rag.py | retrieval quality, audience filtering, no personal data indexed, admin-only management, cache refresh, citations, prompt-injection handling |
| test_app_login.py, test_pages_smoke.py | end-to-end login/navigation, every page for every role, wrong-role refusal |
