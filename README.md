# 🎓 Smart Student Performance System

**AI-Powered Smart Student Performance Prediction, Learning Analytics & Teacher Feedback Management System**

A complete, ready-to-run web application (Python + Streamlit + SQLite) with three role-based portals, machine-learning
predictions with SHAP explanations, an AI study assistant (with a built-in demo mode) and controlled AI agents.

> ⚠️ **All data is synthetic demonstration data.** Model metrics describe how well the models fit this synthetic data, not real-world
> accuracy. Predictions are estimates that support human decisions - they never replace them.

---

## 🚀 Quick start (Windows)

1. **Install Python 3.10 or newer** from <https://www.python.org/downloads/> (tick **"Add python.exe to PATH"**).
2. **Extract the ZIP** anywhere (for example `C:\Smart_Student_Performance_System`).
3. **Double-click `setup.bat`** (one time, takes a few minutes: creates a virtual environment, installs dependencies, upgrades the database,
   trains the models and self-tests the logins).
4. **Double-click `run.bat`** - the app opens in your browser at <http://localhost:8501>.

PowerShell alternative:
```powershell
cd C:\Smart_Student_Performance_System
.\setup.bat
.\run.bat
```
macOS / Linux: `./setup.sh` then `./run.sh`.

## 🔑 Demo logins

| Role | Username | Password | Notes |
|---|---|---|---|
| Student | `student001` … `student100` | `Student@123` | sees only their own data |
| Teacher | `teacher01` … `teacher10` | `Teacher@123` | `teacher01-05` teach section A, `teacher06-10` teach section B; each sees only their own section |
| Admin | `admin` | `Admin@123` | full administration |

On first sign-in every demo password is silently upgraded to a stronger hash. Please change demo passwords on the **My account** page if you share the app.
Accounts created by an administrator get a one-time temporary password and must set a new one at first sign-in.

## ✨ What is inside

| Area | Features |
|---|---|
| **Student portal** | Overview (CGPA, SGPA, attendance, risk status, recent feedback) · Academic performance (marks, internal components, grades, semester history) · Attendance (subject-wise, monthly trend, warnings) · Curriculum & credits (category limits, credits earned) · Teacher feedback (filter by subject/date) · Progress & predictions (next-semester forecast, SHAP explanations, what-if explorer) · Study planner (weak subjects, weekly plan, goal tracking) · AI study assistant |
| **Teacher portal** | Overview · Student search (ID, name, registration number, section) · Academic performance · **Marks & attendance entry** (validated, auto-recalculates totals, grades, SGPA, CGPA) · **Feedback management** (keyword multi-select, permanent storage, duplicate protection, feedback from other teachers) · Class analytics (descriptive, diagnostic, predictive, prescriptive) · Risk & predictions (SHAP, clusters) · AI teaching assistant · Agents & approvals · Reports & exports |
| **Admin portal** | Overview & system statistics · Users & accounts (create, deactivate, reset password) · Subjects, teacher assignments & enrolment · Semesters, grade scale & rules · Curriculum structure (category credit limits, course catalogue) · Assessment templates A/B/C · Academic & feedback records · Datasets, backups & restore · Knowledge base (RAG) management · ML model registry (versions, metrics, retraining) · Audit log & agent history |
| **Machine learning** | Marks prediction (before the final exam), next-semester SGPA forecast, next-semester risk classification (Low/Moderate/High), K-Means student clustering. Linear/Logistic Regression, Decision Tree, Random Forest compared with student-grouped cross-validation; MAE/MSE/RMSE/R², accuracy/precision/recall/F1/ROC-AUC/confusion matrix, silhouette; Joblib persistence, versioning, prediction history, retraining |
| **Explainable AI** | SHAP feature importance and per-prediction explanations in plain language (automatic fallback method if SHAP is unavailable) |
| **AI assistant (with RAG)** | Student and teacher assistants that **retrieve passages from a knowledge base** (curriculum, grading/attendance rules, study topics, app help, admin-added documents) and cite their sources. **Demo mode works offline with no key.** Add an API key to `.env` to use Anthropic or an OpenAI-compatible service; failures fall back to demo mode automatically |
| **Agentic AI** | Six controlled agents (academic analysis, study planning, attendance monitoring, teacher support, risk analysis, report generation). Tool-based, permission-checked, fully audited; they can only create *proposals* that a teacher/admin approves - they never change marks or records |
| **Reports** | CSV, Excel and PDF exports of student and class reports (audit-logged) |
| **Security** | PBKDF2-HMAC-SHA256 (600,000 iterations, random per-user salt), account lockout, inactive-account checks, idle session timeout, forced password change, parameterised SQL everywhere, role checks in the backend, audit log |

## 🐳 Run with Docker (optional)

If you have Docker Desktop (running), you do not need Python or `setup.bat`:
```powershell
docker compose up --build
```
Open <http://localhost:8501>. Or double-click `run_docker.bat`. The first start takes a few minutes (it builds the image, prepares the database and trains the models).
The database and trained models are stored in Docker volumes, so they survive restarts.

| Task | Command |
|---|---|
| Stop | `Ctrl+C` in the terminal, or `docker compose down` |
| Start again | `docker compose up` |
| Reset to the original demo data | `docker compose down -v` then `docker compose up --build` |
| Run the tests | `docker compose run --rm app python -m pytest -q` |
| Use a real AI model | create a `.env` file next to `docker-compose.yml` with `ANTHROPIC_API_KEY=...` and restart |

## ⚙️ Optional: enable a real AI model

Copy `.env.example` to `.env` and add one key (never share or commit this file):
```
ANTHROPIC_API_KEY=your-key-here      # or OPENAI_API_KEY=...
```
Restart the app. Only anonymised academic summaries are sent (no names, e-mails, roll numbers or IDs).

## 🧪 Tests

Double-click `run_tests.bat` or run `python -m pytest -q`. The suite covers authentication, password hashing, role permissions, student/teacher data
isolation, feedback, marks and SGPA/CGPA calculations, database operations, ML preprocessing/prediction/versioning, SHAP, the AI assistant (including
API failure fallback), agents, exports and every UI page.

## 🗂️ Project structure

```
app/            Streamlit UI: Home.py (router), student/ teacher/ admin/ pages, ui.py (theme), auth.py, components.py
src/
  authentication/  password hashing, login service, object-level access control
  database/        connections, migrations, audit log, backups
  services/        academics, grading (SGPA/CGPA), feedback, marks entry, admin operations, settings
  analytics/       Plotly charts and insight helpers
  ml/              features, training/registry, prediction, SHAP explanations
  llm/             provider abstraction, privacy-preserving context, assistant, demo engine
  rag/             knowledge base (documents, chunks), TF-IDF retriever, built-in document generators
  agents/          agent framework (tools, audit, approvals) and the six agents
  recommendations/ weak-subject detection and weekly study plans
  reports/         CSV / Excel / PDF export
data/synthetic/  demo database (+ pristine copy), original CSV files
models/          trained models (created by setup)
tests/           automated tests        docs/    documentation        notebooks/  evaluation notebook
```

## 📚 More documentation

`docs/curriculum.md` (8-semester plan and credit limits) · `docs/architecture.md` · `docs/database_schema.md` · `docs/user_guide.md` · `docs/ml_methodology.md` · `docs/ai_integration.md` · `docs/rag.md` · Docker: see above ·
`docs/testing.md` · `docs/limitations_and_future_scope.md` · `docs/demo_guide.md` · `docs/project_audit.md`

## ❓ Troubleshooting

* **"Python was not found"** - install Python and tick *Add to PATH*, then run `setup.bat` again.
* **Port already in use** - close other Streamlit windows or run `python -m streamlit run app/Home.py --server.port 8502`.
* **Start over with the original demo data** - sign in as `admin` → *Datasets & backups* → *Reset demo data*.
* **Models missing or from an older scikit-learn** - the app retrains automatically; or run `python setup_project.py --force-train`.
