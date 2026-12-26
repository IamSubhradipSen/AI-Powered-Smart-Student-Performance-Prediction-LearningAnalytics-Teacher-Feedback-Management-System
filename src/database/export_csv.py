"""Write the readable synthetic-dataset CSV files next to the database (data/synthetic/*.csv)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd


def export_synthetic_csvs(conn: sqlite3.Connection, out_dir: str | Path) -> list[str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    queries = {
        "students.csv": "SELECT student_id, roll_number, full_name, email, department, branch, section, admission_year, current_semester FROM students ORDER BY student_id",
        "curriculum_courses.csv": "SELECT course_code, title, category, course_type, ltpj, credits, semester_id, status FROM curriculum_courses ORDER BY category, course_code",
        "academic_records.csv": "SELECT r.student_id, r.semester_id, s.subject_code, s.subject_name, s.category, s.credits, r.internal_total, r.final_exam_marks, "
                                "r.total_marks, r.grade, r.grade_point, ROUND(100.0*a.classes_attended/a.classes_held,1) AS attendance_pct "
                                "FROM subject_results r JOIN subjects s USING(subject_id) LEFT JOIN attendance a ON a.student_id=r.student_id AND a.subject_id=r.subject_id "
                                "ORDER BY r.student_id, r.semester_id, s.subject_code",
        "semester_results.csv": "SELECT student_id, semester_id, sgpa, cgpa, credits_earned FROM semester_results ORDER BY student_id, semester_id",
        "teacher_feedback.csv": "SELECT f.feedback_id, f.student_id, f.teacher_id, s.subject_code, f.semester_id, f.created_at, f.comment, "
                                "GROUP_CONCAT(k.keyword, '; ') AS observations FROM teacher_feedback f JOIN subjects s USING(subject_id) "
                                "LEFT JOIN feedback_items i USING(feedback_id) LEFT JOIN feedback_keywords k USING(keyword_id) GROUP BY f.feedback_id ORDER BY f.feedback_id",
    }
    written = []
    for name, sql in queries.items():
        pd.read_sql_query(sql, conn).to_csv(out / name, index=False)
        written.append(name)
    return written
