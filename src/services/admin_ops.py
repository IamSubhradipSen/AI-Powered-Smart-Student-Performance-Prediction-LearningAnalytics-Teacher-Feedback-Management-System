"""Administrator operations. Every function requires role 'admin' and writes to the audit log."""
from __future__ import annotations

import re
import secrets
import sqlite3
import string

import pandas as pd

from src.authentication import password as pw
from src.authentication.access import AccessDeniedError
from src.authentication.service import AuthUser
from src.database.audit import record_audit, utc_now_iso
from src.services import settings as cfg

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")


class AdminError(ValueError):
    pass


def _admin(user: AuthUser) -> None:
    if user.role != "admin":
        raise AccessDeniedError("Administrators only.")


def generate_temp_password() -> str:
    """Random password that satisfies the password policy."""
    alphabet = string.ascii_letters + string.digits
    while True:
        candidate = "".join(secrets.choice(alphabet) for _ in range(10)) + secrets.choice("@#$!") + secrets.choice(string.digits)
        if not pw.validate_password_strength(candidate):
            return candidate


def _create_account(conn: sqlite3.Connection, username: str, role: str, student_id: str | None, teacher_id: str | None) -> tuple[str, str]:
    if not USERNAME_RE.match(username or ""):
        raise AdminError("Username must be 3-32 characters: letters, digits, dot, dash or underscore.")
    if conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
        raise AdminError("That username is already taken.")
    temp = generate_temp_password()
    rec = pw.hash_password(temp)
    user_id = f"U_{(student_id or teacher_id or username).upper()}"
    if conn.execute("SELECT 1 FROM users WHERE user_id=?", (user_id,)).fetchone():
        user_id += "_" + secrets.token_hex(2).upper()
    conn.execute(
        "INSERT INTO users(user_id, username, password_hash, password_salt, password_iterations, role, student_id, teacher_id, "
        "is_active, must_change_password, password_changed_at) VALUES (?,?,?,?,?,?,?,?,1,1,?)",
        (user_id, username, rec.hash, rec.salt, rec.iterations, role, student_id, teacher_id, utc_now_iso()))
    return user_id, temp


def _next_id(conn: sqlite3.Connection, table: str, column: str, prefix: str, width: int) -> str:
    nums = [int(r[0][len(prefix):]) for r in conn.execute(f"SELECT {column} FROM {table} WHERE {column} LIKE ?", (prefix + "%",))
            if r[0][len(prefix):].isdigit()]
    return f"{prefix}{(max(nums) + 1) if nums else 1:0{width}d}"


def create_student(conn: sqlite3.Connection, admin: AuthUser, full_name: str, email: str, roll_number: str, branch: str,
                   section: str, admission_year: int, current_semester: int, username: str) -> tuple[str, str]:
    """Create student + login. Enrols in subjects up to the current semester. Returns (student_id, temp password)."""
    _admin(admin)
    full_name = (full_name or "").strip()
    if len(full_name) < 2 or len(full_name) > 80:
        raise AdminError("Enter the student's full name.")
    if not EMAIL_RE.match(email or ""):
        raise AdminError("Enter a valid email address.")
    if not (roll_number or "").strip():
        raise AdminError("Roll/registration number is required.")
    if section not in ("A", "B", "C", "D"):
        raise AdminError("Section must be A, B, C or D.")
    if not (2000 <= int(admission_year) <= 2100):
        raise AdminError("Enter a valid admission year.")
    if conn.execute("SELECT 1 FROM students WHERE roll_number=? OR email=?", (roll_number.strip(), email.strip())).fetchone():
        raise AdminError("A student with this roll number or email already exists.")
    student_id = _next_id(conn, "students", "student_id", "STU", 4)
    try:
        conn.execute(
            "INSERT INTO students(student_id, roll_number, full_name, email, branch, section, admission_year, is_active, department, current_semester) "
            "VALUES (?,?,?,?,?,?,?,1,'SCOPE',?)",
            (student_id, roll_number.strip(), full_name, email.strip(), branch.strip() or "B.Tech Data Science", section,
             int(admission_year), int(current_semester)))
        conn.execute("INSERT INTO enrollments(student_id, subject_id) SELECT ?, subject_id FROM subjects WHERE semester_id <= ?",
                     (student_id, int(current_semester)))
        _, temp = _create_account(conn, username, "student", student_id, None)
    except Exception:
        conn.rollback()
        raise
    record_audit(conn, admin.user_id, "student_created", "students", student_id)
    conn.commit()
    return student_id, temp


def create_teacher(conn: sqlite3.Connection, admin: AuthUser, full_name: str, email: str, department: str, username: str) -> tuple[str, str]:
    _admin(admin)
    if len((full_name or "").strip()) < 2:
        raise AdminError("Enter the teacher's full name.")
    if not EMAIL_RE.match(email or ""):
        raise AdminError("Enter a valid email address.")
    if conn.execute("SELECT 1 FROM teachers WHERE email=?", (email.strip(),)).fetchone():
        raise AdminError("A teacher with this email already exists.")
    teacher_id = _next_id(conn, "teachers", "teacher_id", "TCH", 3)
    try:
        conn.execute("INSERT INTO teachers(teacher_id, full_name, email, department, is_active) VALUES (?,?,?,?,1)",
                     (teacher_id, full_name.strip(), email.strip(), department.strip() or "SCOPE"))
        _, temp = _create_account(conn, username, "teacher", None, teacher_id)
    except Exception:
        conn.rollback()
        raise
    record_audit(conn, admin.user_id, "teacher_created", "teachers", teacher_id)
    conn.commit()
    return teacher_id, temp


def set_account_active(conn: sqlite3.Connection, admin: AuthUser, user_id: str, active: bool) -> None:
    _admin(admin)
    if user_id == admin.user_id and not active:
        raise AdminError("You cannot deactivate your own account.")
    row = conn.execute("SELECT role, student_id, teacher_id FROM users WHERE user_id=?", (user_id,)).fetchone()
    if row is None:
        raise AdminError("Unknown user.")
    conn.execute("UPDATE users SET is_active=? WHERE user_id=?", (int(active), user_id))
    record_audit(conn, admin.user_id, "account_activated" if active else "account_deactivated", "users", user_id)
    conn.commit()


def reset_password(conn: sqlite3.Connection, admin: AuthUser, user_id: str) -> str:
    """Set a random temporary password (shown once) and force a change at next login."""
    _admin(admin)
    if conn.execute("SELECT 1 FROM users WHERE user_id=?", (user_id,)).fetchone() is None:
        raise AdminError("Unknown user.")
    temp = generate_temp_password()
    rec = pw.hash_password(temp)
    conn.execute("UPDATE users SET password_hash=?, password_salt=?, password_iterations=?, must_change_password=1, "
                 "failed_attempts=0, locked_until=NULL, password_changed_at=? WHERE user_id=?",
                 (rec.hash, rec.salt, rec.iterations, utc_now_iso(), user_id))
    record_audit(conn, admin.user_id, "password_reset_by_admin", "users", user_id)
    conn.commit()
    return temp


def list_accounts(conn: sqlite3.Connection, admin: AuthUser) -> pd.DataFrame:
    _admin(admin)
    return pd.read_sql_query(
        "SELECT u.user_id, u.username, u.role, COALESCE(s.full_name, t.full_name, 'Administrator') AS name, u.student_id, u.teacher_id, "
        "u.is_active, u.last_login_at, COALESCE(u.must_change_password,0) AS must_change_password FROM users u "
        "LEFT JOIN students s USING(student_id) LEFT JOIN teachers t USING(teacher_id) ORDER BY u.role, u.username", conn)


def set_person_active(conn: sqlite3.Connection, admin: AuthUser, kind: str, person_id: str, active: bool) -> None:
    _admin(admin)
    table, col = {"student": ("students", "student_id"), "teacher": ("teachers", "teacher_id")}[kind]
    if conn.execute(f"SELECT 1 FROM {table} WHERE {col}=?", (person_id,)).fetchone() is None:
        raise AdminError("Unknown record.")
    conn.execute(f"UPDATE {table} SET is_active=? WHERE {col}=?", (int(active), person_id))
    record_audit(conn, admin.user_id, f"{kind}_activated" if active else f"{kind}_deactivated", table, person_id)
    conn.commit()


# ---- academic configuration -----------------------------------------------------------
def create_semester(conn: sqlite3.Connection, admin: AuthUser, name: str) -> int:
    _admin(admin)
    name = (name or "").strip()
    if not name:
        raise AdminError("Semester name is required.")
    if conn.execute("SELECT 1 FROM semesters WHERE semester_name=?", (name,)).fetchone():
        raise AdminError("A semester with this name already exists.")
    next_id = (conn.execute("SELECT COALESCE(MAX(semester_id),0) FROM semesters").fetchone()[0]) + 1
    conn.execute("INSERT INTO semesters(semester_id, semester_name) VALUES (?,?)", (next_id, name))
    record_audit(conn, admin.user_id, "semester_created", "semesters", str(next_id))
    conn.commit()
    return next_id


def rename_semester(conn: sqlite3.Connection, admin: AuthUser, semester_id: int, name: str) -> None:
    _admin(admin)
    name = (name or "").strip()
    if not name:
        raise AdminError("Semester name is required.")
    if conn.execute("SELECT 1 FROM semesters WHERE semester_name=? AND semester_id<>?", (name, semester_id)).fetchone():
        raise AdminError("A semester with this name already exists.")
    conn.execute("UPDATE semesters SET semester_name=? WHERE semester_id=?", (name, semester_id))
    record_audit(conn, admin.user_id, "semester_renamed", "semesters", str(semester_id))
    conn.commit()


COURSE_TYPES = ["Theory", "Lab", "Embedded", "Project", "Soft skill", "Online", "Basket"]


def create_subject(conn: sqlite3.Connection, admin: AuthUser, subject_code: str, subject_name: str, semester_id: int,
                   credits: float, template_id: str, category: str = "DC", course_type: str = "Theory") -> str:
    """Create a subject with its 60-mark assessment structure (Internal 1+2 = 30, template = 30)."""
    _admin(admin)
    code, name = (subject_code or "").strip().upper(), (subject_name or "").strip()
    if not re.match(r"^[A-Z]{3,5}\d{3}[A-Z]?$", code):
        raise AdminError("Subject code looks like BCSE302L or MAT201.")
    if category not in ("FC", "DLES", "DC", "SPE", "PI", "OE") or course_type not in COURSE_TYPES:
        raise AdminError("Choose a valid category and course type.")
    if len(name) < 3:
        raise AdminError("Enter the subject name.")
    if not (0.5 <= float(credits) <= 14) or (float(credits) * 2) != int(float(credits) * 2):
        raise AdminError("Credits must be between 0.5 and 14 in steps of 0.5.")
    if conn.execute("SELECT 1 FROM semesters WHERE semester_id=?", (semester_id,)).fetchone() is None:
        raise AdminError("Unknown semester.")
    tmpl = conn.execute("SELECT 1 FROM assessment_templates WHERE template_id=?", (template_id,)).fetchone()
    if tmpl is None:
        raise AdminError("Unknown assessment template.")
    subject_id = f"{code}_S{int(semester_id)}"
    if conn.execute("SELECT 1 FROM subjects WHERE subject_id=? OR (subject_code=? AND semester_id=?)", (subject_id, code, semester_id)).fetchone():
        raise AdminError("This subject already exists in the semester.")
    conn.execute("INSERT INTO subjects(subject_id, subject_code, subject_name, semester_id, credits, template_id, category, course_type) VALUES (?,?,?,?,?,?,?,?)",
                 (subject_id, code, name, semester_id, float(credits), template_id, category, course_type))
    _write_components(conn, subject_id, template_id)
    record_audit(conn, admin.user_id, "subject_created", "subjects", subject_id, {"template": template_id})
    conn.commit()
    return subject_id


def _write_components(conn: sqlite3.Connection, subject_id: str, template_id: str) -> None:
    conn.execute("INSERT INTO assessment_components(subject_id, component_name, component_type, max_marks, display_order) VALUES (?,?,?,?,?)",
                 (subject_id, "Internal 1", "internal_test", 15.0, 1))
    conn.execute("INSERT INTO assessment_components(subject_id, component_name, component_type, max_marks, display_order) VALUES (?,?,?,?,?)",
                 (subject_id, "Internal 2", "internal_test", 15.0, 2))
    for name, ctype, mx, order in conn.execute(
            "SELECT component_name, component_type, max_marks, display_order FROM assessment_template_components "
            "WHERE template_id=? ORDER BY display_order", (template_id,)).fetchall():
        conn.execute("INSERT INTO assessment_components(subject_id, component_name, component_type, max_marks, display_order) VALUES (?,?,?,?,?)",
                     (subject_id, name, ctype, mx, order))


def change_subject_template(conn: sqlite3.Connection, user: AuthUser, subject_id: str, template_id: str) -> None:
    """Switch assessment template. Blocked once any score exists for the replaced components (protects marks)."""
    if user.role not in ("admin", "teacher"):
        raise AccessDeniedError("Not allowed.")
    if user.role == "teacher":
        ok = conn.execute("SELECT 1 FROM teaching_assignments WHERE teacher_id=? AND subject_id=?", (user.teacher_id, subject_id)).fetchone()
        if not ok:
            raise AccessDeniedError("You do not teach this subject.")
    if conn.execute("SELECT 1 FROM assessment_templates WHERE template_id=?", (template_id,)).fetchone() is None:
        raise AdminError("Unknown template.")
    current = conn.execute("SELECT template_id FROM subjects WHERE subject_id=?", (subject_id,)).fetchone()
    if current is None:
        raise AdminError("Unknown subject.")
    if current[0] == template_id:
        return
    scored = conn.execute(
        "SELECT COUNT(*) FROM assessment_scores a JOIN assessment_components c USING(component_id) "
        "WHERE c.subject_id=? AND c.component_type NOT IN ('internal_test')", (subject_id,)).fetchone()[0]
    if scored:
        raise AdminError("Marks already exist for this subject's quizzes/assignments, so the template cannot be changed.")
    conn.execute("DELETE FROM assessment_components WHERE subject_id=? AND component_type NOT IN ('internal_test')", (subject_id,))
    for name, ctype, mx, order in conn.execute(
            "SELECT component_name, component_type, max_marks, display_order FROM assessment_template_components "
            "WHERE template_id=? ORDER BY display_order", (template_id,)).fetchall():
        conn.execute("INSERT INTO assessment_components(subject_id, component_name, component_type, max_marks, display_order) VALUES (?,?,?,?,?)",
                     (subject_id, name, ctype, mx, order))
    conn.execute("UPDATE subjects SET template_id=? WHERE subject_id=?", (template_id, subject_id))
    record_audit(conn, user.user_id, "subject_template_changed", "subjects", subject_id, {"template": template_id})
    conn.commit()


def update_template_marks(conn: sqlite3.Connection, admin: AuthUser, template_id: str, marks: dict[str, float]) -> None:
    """Edit marks per template component; the three components must total 30 (so internal = 60)."""
    _admin(admin)
    if abs(sum(marks.values()) - 30.0) > 1e-6:
        raise AdminError("Template components must total 30 marks (Internal tests contribute the other 30).")
    if any(v <= 0 for v in marks.values()):
        raise AdminError("Each component needs marks greater than 0.")
    for name, mx in marks.items():
        conn.execute("UPDATE assessment_template_components SET max_marks=? WHERE template_id=? AND component_name=?", (mx, template_id, name))
    record_audit(conn, admin.user_id, "template_updated", "assessment_templates", template_id, marks)
    conn.commit()


def assign_teacher(conn: sqlite3.Connection, admin: AuthUser, teacher_id: str, subject_id: str, section: str, academic_year: str) -> None:
    _admin(admin)
    if conn.execute("SELECT 1 FROM teachers WHERE teacher_id=? AND is_active=1", (teacher_id,)).fetchone() is None:
        raise AdminError("Choose an active teacher.")
    if conn.execute("SELECT 1 FROM subjects WHERE subject_id=?", (subject_id,)).fetchone() is None:
        raise AdminError("Unknown subject.")
    if conn.execute("SELECT 1 FROM teaching_assignments WHERE subject_id=? AND section=? AND academic_year=?",
                    (subject_id, section, academic_year)).fetchone():
        raise AdminError("This subject/section already has a teacher for that year. Remove it first.")
    conn.execute("INSERT INTO teaching_assignments(teacher_id, subject_id, section, academic_year) VALUES (?,?,?,?)",
                 (teacher_id, subject_id, section, academic_year))
    record_audit(conn, admin.user_id, "teacher_assigned", "teaching_assignments", subject_id, {"teacher": teacher_id, "section": section})
    conn.commit()


def remove_assignment(conn: sqlite3.Connection, admin: AuthUser, assignment_id: int) -> None:
    _admin(admin)
    conn.execute("DELETE FROM teaching_assignments WHERE assignment_id=?", (assignment_id,))
    record_audit(conn, admin.user_id, "assignment_removed", "teaching_assignments", str(assignment_id))
    conn.commit()


def enroll_section(conn: sqlite3.Connection, admin: AuthUser, subject_id: str, section: str) -> int:
    _admin(admin)
    cur = conn.execute("INSERT OR IGNORE INTO enrollments(student_id, subject_id) SELECT student_id, ? FROM students "
                       "WHERE section=? AND is_active=1", (subject_id, section))
    record_audit(conn, admin.user_id, "section_enrolled", "enrollments", subject_id, {"section": section, "added": cur.rowcount})
    conn.commit()
    return cur.rowcount


def update_setting(conn: sqlite3.Connection, admin: AuthUser, key: str, value: str) -> None:
    _admin(admin)
    try:
        float(value)
    except ValueError:
        raise AdminError("Settings must be numeric.")
    if key in ("risk_high_sgpa_below", "risk_moderate_sgpa_below"):
        hi = float(value) if key == "risk_high_sgpa_below" else cfg.get_float(conn, "risk_high_sgpa_below", 6.0)
        mo = float(value) if key == "risk_moderate_sgpa_below" else cfg.get_float(conn, "risk_moderate_sgpa_below", 7.0)
        if not (0 < hi < mo <= 10):
            raise AdminError("Thresholds must satisfy 0 < high < moderate <= 10.")
    cfg.set_setting(conn, key, value, admin.user_id)
    conn.commit()
