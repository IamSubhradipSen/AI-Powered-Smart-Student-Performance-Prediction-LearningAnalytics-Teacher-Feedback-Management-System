"""Read-side academic data access. Every student-level function enforces authorisation."""
from __future__ import annotations

import sqlite3
from typing import Any

import pandas as pd

from src.authentication import access
from src.authentication.service import AuthUser
from src.services import settings as cfg


def _df(conn: sqlite3.Connection, sql: str, params: tuple | list = ()) -> pd.DataFrame:
    return pd.read_sql_query(sql, conn, params=list(params))


def _guard(conn: sqlite3.Connection, user: AuthUser, student_id: str) -> None:
    access.require_student_access(conn, user, student_id)


# ----------------------------------------------------------------------------- student level
def student_profile(conn: sqlite3.Connection, user: AuthUser, student_id: str) -> dict[str, Any]:
    _guard(conn, user, student_id)
    row = conn.execute(
        "SELECT student_id, roll_number, full_name, email, department, branch, section, admission_year, current_semester "
        "FROM students WHERE student_id = ?", (student_id,)).fetchone()
    profile = dict(row)
    last = conn.execute(
        "SELECT sgpa, cgpa, semester_id FROM semester_results WHERE student_id=? ORDER BY semester_id DESC LIMIT 1",
        (student_id,)).fetchone()
    profile["latest_sgpa"] = last["sgpa"] if last else None
    profile["cgpa"] = last["cgpa"] if last else None
    profile["latest_result_semester"] = last["semester_id"] if last else None
    att = conn.execute("SELECT SUM(classes_attended)*100.0/NULLIF(SUM(classes_held),0) FROM attendance a "
                       "JOIN subjects s USING(subject_id) WHERE a.student_id=? AND s.semester_id=?",
                       (student_id, profile["latest_result_semester"] or 0)).fetchone()[0]
    profile["latest_attendance_pct"] = round(att, 1) if att is not None else None
    if profile["latest_sgpa"] is not None:
        hi, mo = cfg.risk_thresholds(conn)
        profile["risk_status"] = cfg.risk_category(profile["latest_sgpa"], hi, mo)
    else:
        profile["risk_status"] = "Unknown"
    return profile


def subject_results(conn: sqlite3.Connection, user: AuthUser, student_id: str, semester_id: int | None = None) -> pd.DataFrame:
    _guard(conn, user, student_id)
    sql = ("SELECT r.student_id, r.subject_id, s.subject_code, s.subject_name, r.semester_id, s.credits, s.category, s.course_type, "
           "r.internal_total, r.final_exam_marks, ROUND(r.final_exam_marks*0.4,1) AS final_scaled, "
           "r.total_marks, r.grade, r.grade_point FROM subject_results r JOIN subjects s USING(subject_id) "
           "WHERE r.student_id = ?")
    params: list[Any] = [student_id]
    if semester_id is not None:
        sql += " AND r.semester_id = ?"
        params.append(semester_id)
    return _df(conn, sql + " ORDER BY r.semester_id, s.subject_code", params)


def semester_results(conn: sqlite3.Connection, user: AuthUser, student_id: str) -> pd.DataFrame:
    _guard(conn, user, student_id)
    return _df(conn, "SELECT semester_id, sgpa, cgpa, credits_earned FROM semester_results WHERE student_id=? ORDER BY semester_id",
               [student_id])


def component_scores(conn: sqlite3.Connection, user: AuthUser, student_id: str, semester_id: int | None = None) -> pd.DataFrame:
    _guard(conn, user, student_id)
    sql = ("SELECT s.semester_id, s.subject_id, s.subject_code, s.subject_name, c.component_name, c.component_type, "
           "c.display_order, c.max_marks, a.marks_obtained FROM assessment_scores a "
           "JOIN assessment_components c USING(component_id) JOIN subjects s USING(subject_id) WHERE a.student_id=?")
    params: list[Any] = [student_id]
    if semester_id is not None:
        sql += " AND s.semester_id=?"
        params.append(semester_id)
    return _df(conn, sql + " ORDER BY s.semester_id, s.subject_code, c.display_order", params)


def attendance(conn: sqlite3.Connection, user: AuthUser, student_id: str, semester_id: int | None = None) -> pd.DataFrame:
    _guard(conn, user, student_id)
    sql = ("SELECT s.semester_id, s.subject_id, s.subject_code, s.subject_name, a.classes_held, a.classes_attended, "
           "ROUND(a.classes_attended*100.0/a.classes_held,1) AS attendance_pct FROM attendance a "
           "JOIN subjects s USING(subject_id) WHERE a.student_id=?")
    params: list[Any] = [student_id]
    if semester_id is not None:
        sql += " AND s.semester_id=?"
        params.append(semester_id)
    return _df(conn, sql + " ORDER BY s.semester_id, s.subject_code", params)


def attendance_trend(conn: sqlite3.Connection, user: AuthUser, student_id: str, semester_id: int) -> pd.DataFrame:
    """Monthly attendance % per subject inside a semester (month 1-4)."""
    _guard(conn, user, student_id)
    return _df(conn,
               "SELECT l.month_index, s.subject_code, ROUND(l.classes_attended*100.0/l.classes_held,1) AS attendance_pct "
               "FROM attendance_log l JOIN subjects s USING(subject_id) WHERE l.student_id=? AND s.semester_id=? "
               "ORDER BY l.month_index, s.subject_code", [student_id, semester_id])


def attendance_overall_by_semester(conn: sqlite3.Connection, user: AuthUser, student_id: str) -> pd.DataFrame:
    _guard(conn, user, student_id)
    return _df(conn,
               "SELECT s.semester_id, ROUND(SUM(a.classes_attended)*100.0/SUM(a.classes_held),1) AS attendance_pct "
               "FROM attendance a JOIN subjects s USING(subject_id) WHERE a.student_id=? GROUP BY s.semester_id ORDER BY 1",
               [student_id])


def feedback(conn: sqlite3.Connection, user: AuthUser, student_id: str, subject_id: str | None = None,
             date_from: str | None = None, date_to: str | None = None) -> pd.DataFrame:
    """Feedback entries for one student, newest first. Students only see 'visible' entries."""
    _guard(conn, user, student_id)
    sql = ("SELECT f.feedback_id, f.created_at, substr(f.created_at,1,10) AS feedback_date, substr(f.created_at,12,5) AS feedback_time, "
           "f.semester_id, f.subject_id, s.subject_name, t.teacher_id, t.full_name AS teacher_name, f.comment, f.status, "
           "GROUP_CONCAT(k.keyword, '; ') AS observations, "
           "SUM(CASE WHEN k.category='positive' THEN 1 ELSE 0 END) AS positive_count, "
           "SUM(CASE WHEN k.category='observation' THEN 1 ELSE 0 END) AS improvement_count "
           "FROM teacher_feedback f JOIN subjects s USING(subject_id) JOIN teachers t USING(teacher_id) "
           "LEFT JOIN feedback_items i USING(feedback_id) LEFT JOIN feedback_keywords k USING(keyword_id) "
           "WHERE f.student_id = ?")
    params: list[Any] = [student_id]
    if user.role != "admin":
        sql += " AND f.status = 'visible'"
    if subject_id:
        sql += " AND f.subject_id = ?"
        params.append(subject_id)
    if date_from:
        sql += " AND substr(f.created_at,1,10) >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND substr(f.created_at,1,10) <= ?"
        params.append(date_to)
    return _df(conn, sql + " GROUP BY f.feedback_id ORDER BY f.created_at DESC", params)


def student_subjects(conn: sqlite3.Connection, user: AuthUser, student_id: str) -> pd.DataFrame:
    _guard(conn, user, student_id)
    return _df(conn, "SELECT s.subject_id, s.subject_code, s.subject_name, s.semester_id FROM enrollments e "
                     "JOIN subjects s USING(subject_id) WHERE e.student_id=? ORDER BY s.semester_id, s.subject_code", [student_id])


# ----------------------------------------------------------------------------- cohort level
def _scope_ids(conn: sqlite3.Connection, user: AuthUser, section: str | None) -> list[str]:
    ids = access.accessible_student_ids(conn, user)
    if section and section != "All":
        in_sec = {r[0] for r in conn.execute("SELECT student_id FROM students WHERE section=?", (section,))}
        ids = [i for i in ids if i in in_sec]
    return ids


def _in_clause(ids: list[str]) -> str:
    return ",".join("?" for _ in ids) or "NULL"


def cohort_students(conn: sqlite3.Connection, user: AuthUser, section: str | None = None) -> pd.DataFrame:
    ids = _scope_ids(conn, user, section)
    if not ids:
        return pd.DataFrame(columns=["student_id", "roll_number", "full_name", "section", "branch", "current_semester"])
    return _df(conn, f"SELECT student_id, roll_number, full_name, section, branch, department, current_semester FROM students "
                     f"WHERE student_id IN ({_in_clause(ids)}) ORDER BY student_id", ids)


def cohort_subject_results(conn: sqlite3.Connection, user: AuthUser, section: str | None = None,
                           semester_id: int | None = None, subject_id: str | None = None) -> pd.DataFrame:
    ids = _scope_ids(conn, user, section)
    if not ids:
        return pd.DataFrame()
    sql = ("SELECT r.student_id, st.full_name, st.section, r.subject_id, s.subject_code, s.subject_name, r.semester_id, s.credits, s.category, s.course_type, "
           "r.internal_total, r.final_exam_marks, r.total_marks, r.grade, r.grade_point, "
           "ROUND(a.classes_attended*100.0/a.classes_held,1) AS attendance_pct "
           "FROM subject_results r JOIN subjects s USING(subject_id) JOIN students st USING(student_id) "
           "LEFT JOIN attendance a ON a.student_id=r.student_id AND a.subject_id=r.subject_id "
           f"WHERE r.student_id IN ({_in_clause(ids)})")
    params: list[Any] = list(ids)
    if semester_id is not None:
        sql += " AND r.semester_id=?"; params.append(semester_id)
    if subject_id:
        sql += " AND r.subject_id=?"; params.append(subject_id)
    return _df(conn, sql, params)


def cohort_semester_results(conn: sqlite3.Connection, user: AuthUser, section: str | None = None) -> pd.DataFrame:
    ids = _scope_ids(conn, user, section)
    if not ids:
        return pd.DataFrame()
    return _df(conn, "SELECT sr.student_id, st.full_name, st.section, sr.semester_id, sr.sgpa, sr.cgpa, sr.credits_earned "
                     f"FROM semester_results sr JOIN students st USING(student_id) WHERE sr.student_id IN ({_in_clause(ids)})", ids)


def cohort_component_scores(conn: sqlite3.Connection, user: AuthUser, section: str | None = None,
                            semester_id: int | None = None) -> pd.DataFrame:
    ids = _scope_ids(conn, user, section)
    if not ids:
        return pd.DataFrame()
    sql = ("SELECT a.student_id, s.subject_code, s.semester_id, c.component_name, c.max_marks, a.marks_obtained "
           "FROM assessment_scores a JOIN assessment_components c USING(component_id) JOIN subjects s USING(subject_id) "
           f"WHERE a.student_id IN ({_in_clause(ids)})")
    params: list[Any] = list(ids)
    if semester_id is not None:
        sql += " AND s.semester_id=?"; params.append(semester_id)
    return _df(conn, sql, params)


def cohort_feedback_counts(conn: sqlite3.Connection, user: AuthUser, section: str | None = None) -> pd.DataFrame:
    ids = _scope_ids(conn, user, section)
    if not ids:
        return pd.DataFrame()
    return _df(conn, "SELECT f.student_id, f.semester_id, k.category, COUNT(*) AS n FROM teacher_feedback f "
                     "JOIN feedback_items i USING(feedback_id) JOIN feedback_keywords k USING(keyword_id) "
                     f"WHERE f.status='visible' AND f.student_id IN ({_in_clause(ids)}) GROUP BY 1,2,3", ids)


def semesters(conn: sqlite3.Connection) -> pd.DataFrame:
    return _df(conn, "SELECT semester_id, semester_name FROM semesters ORDER BY semester_id")


def teacher_subject_list(conn: sqlite3.Connection, user: AuthUser) -> pd.DataFrame:
    if user.role == "teacher" and user.teacher_id:
        return _df(conn, "SELECT ta.subject_id, s.subject_code, s.subject_name, s.semester_id, ta.section, s.template_id, ta.academic_year "
                         "FROM teaching_assignments ta JOIN subjects s USING(subject_id) WHERE ta.teacher_id=? "
                         "ORDER BY s.semester_id, s.subject_code, ta.section", [user.teacher_id])
    if user.role == "admin":
        return _df(conn, "SELECT ta.subject_id, s.subject_code, s.subject_name, s.semester_id, ta.section, s.template_id, ta.academic_year "
                         "FROM teaching_assignments ta JOIN subjects s USING(subject_id) ORDER BY s.semester_id, s.subject_code, ta.section")
    return pd.DataFrame(columns=["subject_id", "subject_code", "subject_name", "semester_id", "section"])
