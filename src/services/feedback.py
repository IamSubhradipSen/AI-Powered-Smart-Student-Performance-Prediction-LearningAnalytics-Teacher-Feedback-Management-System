"""Permanent teacher feedback: structured observations, never automatic judgements."""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime

import pandas as pd

from src.authentication import access
from src.authentication.access import AccessDeniedError
from src.authentication.service import AuthUser
from src.database.audit import record_audit
from src.database.migrations_v2 import feedback_fingerprint

MAX_COMMENT_LENGTH = 500


class FeedbackError(ValueError):
    pass


class DuplicateFeedbackError(FeedbackError):
    pass


def list_keywords(conn: sqlite3.Connection, active_only: bool = True) -> pd.DataFrame:
    sql = "SELECT keyword_id, keyword, category FROM feedback_keywords"
    if active_only:
        sql += " WHERE is_active = 1"
    return pd.read_sql_query(sql + " ORDER BY category DESC, keyword_id", conn)


def _clean_comment(comment: str | None) -> str:
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", (comment or "")).strip()
    if len(text) > MAX_COMMENT_LENGTH:
        raise FeedbackError(f"Comment is too long (maximum {MAX_COMMENT_LENGTH} characters).")
    return text


def submit_feedback(conn: sqlite3.Connection, user: AuthUser, student_id: str, subject_id: str,
                    keyword_ids: list[int], comment: str | None = None) -> int:
    """Store one feedback entry permanently. Returns feedback_id."""
    if user.role != "teacher" or not user.teacher_id:
        raise AccessDeniedError("Only teachers can submit feedback.")
    if not access.can_submit_feedback(conn, user, student_id, subject_id):
        raise AccessDeniedError("You can only give feedback for subjects you teach to this student's section.")
    ids = sorted({int(k) for k in keyword_ids})
    if not ids:
        raise FeedbackError("Select at least one feedback keyword.")
    valid = {r[0] for r in conn.execute("SELECT keyword_id FROM feedback_keywords WHERE is_active=1")}
    if not set(ids) <= valid:
        raise FeedbackError("One or more selected keywords are not valid.")
    text = _clean_comment(comment)
    semester_id = conn.execute("SELECT semester_id FROM subjects WHERE subject_id=?", (subject_id,)).fetchone()[0]
    now = datetime.now()
    fp = feedback_fingerprint(student_id, user.teacher_id, subject_id, ids, text, now.strftime("%Y-%m-%d"))
    if conn.execute("SELECT 1 FROM teacher_feedback WHERE fingerprint=?", (fp,)).fetchone():
        raise DuplicateFeedbackError("This exact feedback was already submitted today for this student and subject.")
    try:
        cur = conn.execute(
            "INSERT INTO teacher_feedback(student_id, teacher_id, subject_id, semester_id, comment, created_at, status, fingerprint) "
            "VALUES (?,?,?,?,?,?, 'visible', ?)",
            (student_id, user.teacher_id, subject_id, semester_id, text, now.isoformat(timespec="seconds"), fp))
        conn.executemany("INSERT INTO feedback_items(feedback_id, keyword_id) VALUES (?,?)", [(cur.lastrowid, i) for i in ids])
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise DuplicateFeedbackError("Duplicate feedback detected.") from exc
    record_audit(conn, user.user_id, "feedback_submitted", "teacher_feedback", str(cur.lastrowid),
                 {"student_id": student_id, "subject_id": subject_id, "keywords": len(ids)})
    conn.commit()
    return int(cur.lastrowid)


def my_submitted_feedback(conn: sqlite3.Connection, user: AuthUser, limit: int = 200) -> pd.DataFrame:
    if user.role != "teacher" or not user.teacher_id:
        raise AccessDeniedError("Teachers only.")
    return pd.read_sql_query(
        "SELECT f.feedback_id, f.created_at, f.student_id, st.full_name, s.subject_name, f.comment, f.status, "
        "GROUP_CONCAT(k.keyword, '; ') AS observations FROM teacher_feedback f JOIN students st USING(student_id) "
        "JOIN subjects s USING(subject_id) LEFT JOIN feedback_items i USING(feedback_id) "
        "LEFT JOIN feedback_keywords k USING(keyword_id) WHERE f.teacher_id=? GROUP BY f.feedback_id "
        "ORDER BY f.created_at DESC LIMIT ?", conn, params=[user.teacher_id, limit])


def all_feedback(conn: sqlite3.Connection, user: AuthUser) -> pd.DataFrame:
    if user.role != "admin":
        raise AccessDeniedError("Administrators only.")
    return pd.read_sql_query(
        "SELECT f.feedback_id, f.created_at, f.student_id, st.full_name AS student_name, t.full_name AS teacher_name, "
        "s.subject_name, f.semester_id, f.comment, f.status, GROUP_CONCAT(k.keyword, '; ') AS observations "
        "FROM teacher_feedback f JOIN students st USING(student_id) JOIN teachers t USING(teacher_id) JOIN subjects s USING(subject_id) "
        "LEFT JOIN feedback_items i USING(feedback_id) LEFT JOIN feedback_keywords k USING(keyword_id) "
        "GROUP BY f.feedback_id ORDER BY f.created_at DESC", conn)


def set_feedback_visibility(conn: sqlite3.Connection, user: AuthUser, feedback_id: int, visible: bool) -> None:
    """Admins may hide/unhide a record (it is never deleted)."""
    if user.role != "admin":
        raise AccessDeniedError("Administrators only.")
    conn.execute("UPDATE teacher_feedback SET status=? WHERE feedback_id=?", ("visible" if visible else "hidden", feedback_id))
    record_audit(conn, user.user_id, "feedback_visibility_changed", "teacher_feedback", str(feedback_id), {"visible": visible})
    conn.commit()
