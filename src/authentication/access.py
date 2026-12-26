"""Object-level access control, enforced in the backend (not by hiding UI).

Rules
-----
* student: only their own ``student_id``.
* teacher: a student is accessible when the teacher has a ``teaching_assignments``
  row for the student's section AND the student is enrolled in that subject.
  Teachers may see the student's results/feedback across all subjects once
  authorised (specification section 8B). Inactive students are hidden.
* admin: all students.

Call ``require_*`` before returning any student data to the UI or to an AI tool.
"""
from __future__ import annotations

import sqlite3

from src.authentication.service import AuthUser


class AccessDeniedError(PermissionError):
    """Raised when a user asks for data they are not authorised to see."""


_TEACHER_STUDENT_SQL = """
SELECT 1
FROM students st
JOIN teaching_assignments ta ON ta.section = st.section AND ta.teacher_id = ?
JOIN enrollments e ON e.student_id = st.student_id AND e.subject_id = ta.subject_id
WHERE st.student_id = ? AND st.is_active = 1
LIMIT 1
"""


def can_view_student(conn: sqlite3.Connection, user: AuthUser, student_id: str) -> bool:
    if not isinstance(student_id, str) or not student_id:
        return False
    if user.role == "admin":
        return conn.execute("SELECT 1 FROM students WHERE student_id = ?", (student_id,)).fetchone() is not None
    if user.role == "student":
        return user.student_id is not None and user.student_id == student_id
    if user.role == "teacher" and user.teacher_id:
        return conn.execute(_TEACHER_STUDENT_SQL, (user.teacher_id, student_id)).fetchone() is not None
    return False


def require_student_access(conn: sqlite3.Connection, user: AuthUser, student_id: str) -> None:
    if not can_view_student(conn, user, student_id):
        raise AccessDeniedError("You are not authorised to view this student.")


def accessible_student_ids(conn: sqlite3.Connection, user: AuthUser) -> list[str]:
    if user.role == "admin":
        rows = conn.execute("SELECT student_id FROM students ORDER BY student_id").fetchall()
    elif user.role == "student" and user.student_id:
        rows = conn.execute("SELECT student_id FROM students WHERE student_id = ?", (user.student_id,)).fetchall()
    elif user.role == "teacher" and user.teacher_id:
        rows = conn.execute(
            "SELECT DISTINCT st.student_id FROM students st"
            " JOIN teaching_assignments ta ON ta.section = st.section AND ta.teacher_id = ?"
            " JOIN enrollments e ON e.student_id = st.student_id AND e.subject_id = ta.subject_id"
            " WHERE st.is_active = 1 ORDER BY st.student_id",
            (user.teacher_id,),
        ).fetchall()
    else:
        rows = []
    return [r[0] for r in rows]


def teacher_assignments(conn: sqlite3.Connection, user: AuthUser) -> list[tuple[str, str]]:
    """(subject_id, section) pairs the teacher manages. Empty for non-teachers."""
    if user.role != "teacher" or not user.teacher_id:
        return []
    rows = conn.execute(
        "SELECT subject_id, section FROM teaching_assignments WHERE teacher_id = ? ORDER BY subject_id, section",
        (user.teacher_id,),
    ).fetchall()
    return [(r[0], r[1]) for r in rows]


def can_manage_subject_section(conn: sqlite3.Connection, user: AuthUser, subject_id: str, section: str) -> bool:
    """Who may enter marks/attendance for a subject+section (teacher assigned, or admin)."""
    if user.role == "admin":
        return True
    if user.role != "teacher" or not user.teacher_id:
        return False
    return conn.execute(
        "SELECT 1 FROM teaching_assignments WHERE teacher_id = ? AND subject_id = ? AND section = ?",
        (user.teacher_id, subject_id, section),
    ).fetchone() is not None


def can_submit_feedback(conn: sqlite3.Connection, user: AuthUser, student_id: str, subject_id: str) -> bool:
    """A teacher may give feedback only for a subject they teach to that student's section."""
    if user.role != "teacher" or not user.teacher_id:
        return False
    return conn.execute(
        "SELECT 1 FROM students st"
        " JOIN teaching_assignments ta ON ta.section = st.section"
        " JOIN enrollments e ON e.student_id = st.student_id AND e.subject_id = ta.subject_id"
        " WHERE st.student_id = ? AND st.is_active = 1 AND ta.teacher_id = ? AND ta.subject_id = ?",
        (student_id, user.teacher_id, subject_id),
    ).fetchone() is not None
