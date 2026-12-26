"""Marks and attendance entry by authorised teachers, with validation and automatic recalculation."""
from __future__ import annotations

import math
import sqlite3
from datetime import date
from typing import Any

import pandas as pd

from src.authentication import access
from src.authentication.access import AccessDeniedError
from src.authentication.service import AuthUser
from src.database.audit import record_audit
from src.database.migrations_v2 import _split_attendance
from src.services import grading
from src.services import settings as cfg


class ValidationFailed(ValueError):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors[:5]))


def components_for_subject(conn: sqlite3.Connection, subject_id: str) -> pd.DataFrame:
    return pd.read_sql_query(
        "SELECT component_id, component_name, component_type, max_marks, display_order FROM assessment_components "
        "WHERE subject_id=? ORDER BY display_order, component_id", conn, params=[subject_id])


def marks_grid(conn: sqlite3.Connection, user: AuthUser, subject_id: str, section: str) -> pd.DataFrame:
    """Wide table: one row per student, one column per component, plus final exam (raw /100)."""
    if not access.can_manage_subject_section(conn, user, subject_id, section):
        raise AccessDeniedError("You do not manage this subject/section.")
    comps = components_for_subject(conn, subject_id)
    students = pd.read_sql_query(
        "SELECT st.student_id, st.roll_number, st.full_name FROM students st JOIN enrollments e USING(student_id) "
        "WHERE e.subject_id=? AND st.section=? AND st.is_active=1 ORDER BY st.student_id", conn, params=[subject_id, section])
    scores = pd.read_sql_query(
        "SELECT a.student_id, c.component_name, a.marks_obtained FROM assessment_scores a "
        "JOIN assessment_components c USING(component_id) WHERE c.subject_id=?", conn, params=[subject_id])
    wide = scores.pivot_table(index="student_id", columns="component_name", values="marks_obtained", aggfunc="first")
    final = pd.read_sql_query("SELECT student_id, final_exam_marks AS `Final exam (/100)` FROM subject_results WHERE subject_id=?",
                              conn, params=[subject_id]).set_index("student_id")
    grid = students.set_index("student_id").join(wide).join(final)
    ordered = [c for c in comps["component_name"] if c in grid.columns]
    cols = ["roll_number", "full_name"] + ordered + (["Final exam (/100)"] if "Final exam (/100)" in grid.columns else [])
    for c in ordered + ["Final exam (/100)"]:
        if c not in grid.columns:
            grid[c] = float("nan")
    grid = grid[["roll_number", "full_name"] + ordered + ["Final exam (/100)"]]
    return grid.reset_index()


def _num(value: Any) -> float | None:
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"'{value}' is not a number")
    return None if math.isnan(f) else f


def save_marks(conn: sqlite3.Connection, user: AuthUser, subject_id: str, section: str, rows: list[dict[str, Any]]) -> int:
    """Validate and save marks. rows: {student_id, <component name>: value, 'Final exam (/100)': value}.

    All-or-nothing: if any row is invalid nothing is written (``ValidationFailed``).
    Returns the number of students updated.
    """
    if not access.can_manage_subject_section(conn, user, subject_id, section):
        raise AccessDeniedError("You do not manage this subject/section.")
    comps = components_for_subject(conn, subject_id)
    maxima = dict(zip(comps["component_name"], comps["max_marks"]))
    comp_ids = dict(zip(comps["component_name"], comps["component_id"]))
    sem = conn.execute("SELECT semester_id FROM subjects WHERE subject_id=?", (subject_id,)).fetchone()
    if sem is None:
        raise ValidationFailed(["Unknown subject."])
    allowed = {r[0] for r in conn.execute(
        "SELECT st.student_id FROM students st JOIN enrollments e USING(student_id) WHERE e.subject_id=? AND st.section=?",
        (subject_id, section))}
    scale = cfg.load_grade_scale(conn)
    final_max = cfg.get_float(conn, "final_exam_max", 100.0)
    scaled_to = cfg.get_float(conn, "final_exam_scaled_to", 40.0)
    errors: list[str] = []
    prepared: list[tuple[str, dict[str, float], float, float]] = []
    for row in rows:
        sid = row.get("student_id")
        if sid not in allowed:
            errors.append(f"{sid}: not enrolled in this subject/section.")
            continue
        scores: dict[str, float] = {}
        ok = True
        for name, mx in maxima.items():
            try:
                val = _num(row.get(name))
            except ValueError as exc:
                errors.append(f"{sid} {name}: {exc}"); ok = False; continue
            if val is None:
                errors.append(f"{sid} {name}: value required."); ok = False
            elif not (0 <= val <= mx):
                errors.append(f"{sid} {name}: must be between 0 and {mx:g}."); ok = False
            else:
                scores[name] = val
        try:
            final = _num(row.get("Final exam (/100)"))
        except ValueError as exc:
            errors.append(f"{sid} final exam: {exc}"); ok = False; final = None
        if final is None and ok:
            errors.append(f"{sid} final exam: value required."); ok = False
        elif final is not None and not (0 <= final <= final_max):
            errors.append(f"{sid} final exam: must be between 0 and {final_max:g}."); ok = False
        if ok:
            internal = round(sum(scores.values()), 1)
            prepared.append((sid, scores, internal, final))  # type: ignore[arg-type]
    if errors:
        raise ValidationFailed(errors)
    if abs(sum(maxima.values()) - cfg.get_float(conn, "internal_max", 60.0)) > 1e-6:
        raise ValidationFailed(["Subject assessment components do not total the configured internal maximum."])
    for sid, scores, internal, final in prepared:
        for name, val in scores.items():
            conn.execute(
                "INSERT INTO assessment_scores(student_id, component_id, marks_obtained, recorded_at) VALUES (?,?,?, CURRENT_TIMESTAMP) "
                "ON CONFLICT(student_id, component_id) DO UPDATE SET marks_obtained=excluded.marks_obtained, recorded_at=CURRENT_TIMESTAMP",
                (sid, int(comp_ids[name]), val))
        total = grading.total_marks(internal, final, scaled_to, final_max)
        rule = cfg.grade_for(total, scale)
        conn.execute(
            "INSERT INTO subject_results(student_id, subject_id, semester_id, internal_total, final_exam_marks, total_marks, grade, grade_point) "
            "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(student_id, subject_id) DO UPDATE SET internal_total=excluded.internal_total, "
            "final_exam_marks=excluded.final_exam_marks, total_marks=excluded.total_marks, grade=excluded.grade, "
            "grade_point=excluded.grade_point", (sid, subject_id, sem[0], internal, final, total, rule.grade, rule.grade_point))
        grading.recalc_student(conn, sid)
    record_audit(conn, user.user_id, "marks_saved", "subject_results", subject_id, {"section": section, "students": len(prepared)})
    conn.commit()
    return len(prepared)


def attendance_grid(conn: sqlite3.Connection, user: AuthUser, subject_id: str, section: str) -> pd.DataFrame:
    if not access.can_manage_subject_section(conn, user, subject_id, section):
        raise AccessDeniedError("You do not manage this subject/section.")
    return pd.read_sql_query(
        "SELECT st.student_id, st.roll_number, st.full_name, a.classes_held, a.classes_attended FROM students st "
        "JOIN enrollments e USING(student_id) LEFT JOIN attendance a ON a.student_id=st.student_id AND a.subject_id=e.subject_id "
        "WHERE e.subject_id=? AND st.section=? AND st.is_active=1 ORDER BY st.student_id", conn, params=[subject_id, section])


def save_attendance(conn: sqlite3.Connection, user: AuthUser, subject_id: str, section: str, rows: list[dict[str, Any]]) -> int:
    if not access.can_manage_subject_section(conn, user, subject_id, section):
        raise AccessDeniedError("You do not manage this subject/section.")
    allowed = {r[0] for r in conn.execute(
        "SELECT st.student_id FROM students st JOIN enrollments e USING(student_id) WHERE e.subject_id=? AND st.section=?",
        (subject_id, section))}
    errors, prepared = [], []
    for row in rows:
        sid = row.get("student_id")
        if sid not in allowed:
            errors.append(f"{sid}: not enrolled in this subject/section."); continue
        try:
            held, att = _num(row.get("classes_held")), _num(row.get("classes_attended"))
        except ValueError as exc:
            errors.append(f"{sid}: {exc}"); continue
        if held is None or att is None:
            errors.append(f"{sid}: both values are required."); continue
        if held != int(held) or att != int(att) or held <= 0 or att < 0:
            errors.append(f"{sid}: use whole numbers (classes held > 0, attended >= 0)."); continue
        if att > held:
            errors.append(f"{sid}: attended ({int(att)}) cannot exceed held ({int(held)})."); continue
        prepared.append((sid, int(held), int(att)))
    if errors:
        raise ValidationFailed(errors)
    import random
    for sid, held, att in prepared:
        conn.execute(
            "INSERT INTO attendance(student_id, subject_id, classes_held, classes_attended, attendance_date) VALUES (?,?,?,?,?) "
            "ON CONFLICT(student_id, subject_id) DO UPDATE SET classes_held=excluded.classes_held, "
            "classes_attended=excluded.classes_attended, attendance_date=excluded.attendance_date",
            (sid, subject_id, held, att, date.today().isoformat()))
        conn.execute("DELETE FROM attendance_log WHERE student_id=? AND subject_id=?", (sid, subject_id))
        rng = random.Random(f"{sid}{subject_id}{held}{att}")
        for m, (h, a) in enumerate(_split_attendance(rng, held, att), start=1):
            conn.execute("INSERT INTO attendance_log(student_id, subject_id, month_index, classes_held, classes_attended) VALUES (?,?,?,?,?)",
                         (sid, subject_id, m, h, a))
    record_audit(conn, user.user_id, "attendance_saved", "attendance", subject_id, {"section": section, "students": len(prepared)})
    conn.commit()
    return len(prepared)
