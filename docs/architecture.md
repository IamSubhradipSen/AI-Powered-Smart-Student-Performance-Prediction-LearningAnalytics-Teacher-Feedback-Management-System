# Architecture

```
Browser ── Streamlit pages (app/) ── services & domain logic (src/) ── SQLite (data/synthetic/*.db)
                │                         │
                │                         ├─ authentication/  hashing, login, object-level access rules
                │                         ├─ services/        academics · grading · feedback · marks · admin_ops · settings
                │                         ├─ ml/              features · models (train/registry) · predict · explain (SHAP)
                │                         ├─ llm/             provider abstraction · context (privacy) · assistant · demo engine
                │                         ├─ agents/          framework (tools, audit, approvals) · six agents
                │                         └─ analytics/ reports/ recommendations/
                └─ ui.py (themes, cards, downloads) · auth.py (session) · components.py
```

## Principles
* **UI has no business logic.** Pages call services; services enforce authorisation and write the audit log.
* **Backend authorisation.** Every student-level query calls `access.require_student_access`; teachers are limited by
  `teaching_assignments` (section + enrolled subject); students only see their own `student_id`. Hiding menu items is never the only protection.
* **Every page also calls `auth.require_role(...)`** so opening another role's page by URL shows a permission error.
* **Navigation** is built per role in `app/Home.py` with `st.navigation`; pages not in the list cannot be opened.
* **Parameterised SQL only.** The few dynamic identifiers (table names) come from fixed in-code lists.
* **Migrations** (`src/database/migrations*.py`) are additive and idempotent; a backup is taken before changes.
* **Models** are trained by `setup_project.py` (or on first use), saved with Joblib under `models/`, registered in `ml_models`
  with metrics and versions, and reloaded safely (corrupt/incompatible files trigger retraining).
* **Agents** use a registry of tools; the only write tool is `propose_action` (status *pending*); humans approve in the UI.

## Session & security
Idle timeout (30 min, configurable), per-run re-validation of the account (deactivation takes effect immediately), lockout after 5 failures
(15 min), generic login error, forced password change for admin-created accounts, PBKDF2-HMAC-SHA256 with 600,000 iterations and
random salts (legacy Phase 1 hashes are upgraded transparently at first successful login).
