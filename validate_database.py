"""Database health check.   Usage:  python validate_database.py [path-to.db]

Verifies integrity, foreign keys, the 60-mark internal structure, total/grade/SGPA/CGPA consistency, attendance
breakdown sums and feedback structure. Exit code 0 = healthy.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.database.connection import DEFAULT_DB_PATH  # noqa: E402
from src.services import grading  # noqa: E402
from src.services import settings as cfg  # noqa: E402

COUNT_TABLES = ["students", "teachers", "users", "subjects", "enrollments", "subject_results", "semester_results", "attendance",
                "assessment_components", "assessment_scores", "teacher_feedback", "feedback_items", "feedback_keywords"]


def run(db_path: str | Path = DEFAULT_DB_PATH, verbose: bool = True) -> list[str]:
    problems: list[str] = []
    conn = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)   # as_uri() keeps Windows paths valid
    conn.row_factory = sqlite3.Row

    def say(msg: str) -> None:
        if verbose:
            print(msg)

    for t in COUNT_TABLES:
        say(f"  {t:<24}{conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]:>7}")
    if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        problems.append("SQLite integrity_check failed")
    fk = conn.execute("PRAGMA foreign_key_check").fetchall()
    if fk:
        problems.append(f"{len(fk)} foreign key violations")
    bad = conn.execute("SELECT subject_id, SUM(max_marks) FROM assessment_components GROUP BY subject_id HAVING SUM(max_marks) <> 60").fetchall()
    if bad:
        problems.append(f"{len(bad)} subjects whose internal components do not total 60")
    scale = cfg.load_grade_scale(conn)
    wrong = 0
    for r in conn.execute("SELECT total_marks, grade, grade_point, internal_total, final_exam_marks FROM subject_results"):
        if abs(grading.total_marks(r["internal_total"], r["final_exam_marks"]) - r["total_marks"]) > 0.051:
            wrong += 1
        g = cfg.grade_for(r["total_marks"], scale)
        if (g.grade, g.grade_point) != (r["grade"], r["grade_point"]):
            wrong += 1
    if wrong:
        problems.append(f"{wrong} subject results disagree with total/grade rules")
    sem = {(r[0], r[1]): (r[2], r[3]) for r in conn.execute("SELECT student_id, semester_id, sgpa, cgpa FROM semester_results")}
    rows: dict[str, dict[int, list[tuple[float, float]]]] = {}
    for r in conn.execute("SELECT r.student_id, r.semester_id, r.grade_point, s.credits FROM subject_results r JOIN subjects s USING(subject_id)"):
        rows.setdefault(r[0], {}).setdefault(r[1], []).append((r[2], r[3]))
    mism = 0
    for sid, by_sem in rows.items():
        order = sorted(by_sem)
        cg = grading.cgpa_progression([by_sem[s] for s in order])
        for s, c in zip(order, cg):
            sg, cgv = sem.get((sid, s), (None, None))
            if sg is None or abs(sg - grading.sgpa(by_sem[s])) > 0.051 or abs(cgv - c) > 0.011:
                mism += 1
    if mism:
        problems.append(f"{mism} SGPA/CGPA values disagree with subject results")
    if conn.execute("SELECT COUNT(*) FROM attendance WHERE classes_attended > classes_held").fetchone()[0]:
        problems.append("attendance rows with attended > held")
    if conn.execute("SELECT COUNT(*) FROM subjects WHERE template_id IS NULL").fetchone()[0]:
        problems.append("subjects without an assessment template")
    dup = conn.execute("SELECT COUNT(*) FROM (SELECT fingerprint FROM teacher_feedback GROUP BY fingerprint HAVING COUNT(*)>1)").fetchone()[0]
    if dup:
        problems.append("duplicate feedback entries")
    if conn.execute("SELECT name FROM sqlite_master WHERE name='curriculum_categories'").fetchone():
        from src.services import curriculum
        problems += curriculum.validate_plan(conn)
    conn.close()
    return problems


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DB_PATH
    print(f"Validating {target}")
    issues = run(target)
    if issues:
        print("PROBLEMS FOUND:")
        for i in issues:
            print(" -", i)
        sys.exit(1)
    print("Database is healthy: integrity, foreign keys, 60-mark structure, totals, grades, SGPA/CGPA all consistent.")
