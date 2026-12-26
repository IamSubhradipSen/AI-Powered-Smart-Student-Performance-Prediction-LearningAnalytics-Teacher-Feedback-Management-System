"""One-command project setup:   python setup_project.py

1. checks Python and required packages   2. upgrades the database (with an automatic backup)
3. validates the data                     4. trains the machine-learning models
5. self-tests the demo logins on a temporary copy of the database
Options: --skip-train (do not train models)   --force-train (retrain even if models exist)
"""
from __future__ import annotations

import importlib
import importlib.util
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

REQUIRED = {"pandas": "pandas", "numpy": "numpy", "sklearn": "scikit-learn", "streamlit": "streamlit", "plotly": "plotly", "joblib": "joblib",
            "openpyxl": "openpyxl", "reportlab": "reportlab", "dotenv": "python-dotenv"}


def step(n: int, text: str) -> None:
    print(f"\n[{n}/5] {text}")


def main() -> int:
    skip_train, force = "--skip-train" in sys.argv, "--force-train" in sys.argv
    step(1, "Checking Python and packages")
    if sys.version_info < (3, 10):
        print("  ERROR: Python 3.10 or newer is required."); return 1
    print(f"  Python {sys.version.split()[0]}")
    missing = [pkg for mod, pkg in REQUIRED.items() if importlib.util.find_spec(mod) is None]
    if missing:
        print("  ERROR: missing packages:", ", ".join(missing), "\n  Run setup.bat (or: pip install -r requirements.txt)"); return 1
    print("  All required packages are installed.")
    print("  SHAP (explainability):", "available" if importlib.util.find_spec("shap") else "not installed - a built-in fallback explanation method will be used")

    from src.database.connection import get_db_path
    from src.database.migrations import migrate
    db = get_db_path()
    step(2, f"Preparing the database ({db.name})")
    if not db.exists():
        pristine = ROOT / "data" / "synthetic" / "pristine" / "student_performance_demo.db"
        if not pristine.exists():
            print("  ERROR: database not found."); return 1
        db.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pristine, db)
        print("  Database restored from the pristine demo copy.")
    applied = migrate(db)
    print("  Applied migrations:", ", ".join(applied) if applied else "none needed (up to date)")

    step(3, "Validating the data")
    import validate_database
    problems = validate_database.run(db, verbose=False)
    if problems:
        print("  PROBLEMS:", *problems, sep="\n   - "); return 1
    print("  Database is healthy (integrity, 60-mark structure, grades, SGPA/CGPA).")

    step(4, "Training machine-learning models")
    from src.ml import models as M
    conn = sqlite3.connect(db); conn.row_factory = sqlite3.Row
    try:
        if skip_train:
            print("  Skipped (--skip-train). The app will train them on first use.")
        elif not force and all(M.load_bundle(conn, t) is not None for t in M.TASKS):
            print("  Models already trained and loadable.")
        else:
            print("  Training (this takes about a minute)...")
            summary = M.train_all(conn, created_by="setup", quick=False)
            for task, s in summary.items():
                print(f"   - {task:<10} {s['algorithm']}")
    finally:
        conn.close()

    step(5, "Self-testing the demo logins (on a temporary copy)")
    from src.authentication.service import authenticate
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "check.db"
        shutil.copy2(db, copy)
        c = sqlite3.connect(copy); c.row_factory = sqlite3.Row
        for user, pw in (("student001", "Student@123"), ("teacher01", "Teacher@123"), ("admin", "Admin@123")):
            u = authenticate(c, user, pw)
            print(f"  {u.role:<8} {user:<12} OK")
        c.close()
    print("\nSetup complete!  Start the app with:  run.bat   (or: python -m streamlit run app/Home.py)")
    print("Demo logins:  student001 / Student@123   teacher01 / Teacher@123   admin / Admin@123")
    return 0


if __name__ == "__main__":
    sys.exit(main())
