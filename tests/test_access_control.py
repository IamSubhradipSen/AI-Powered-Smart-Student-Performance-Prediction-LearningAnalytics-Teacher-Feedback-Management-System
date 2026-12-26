import pytest

from src.authentication import access
from src.authentication.access import AccessDeniedError
from src.authentication.service import AuthUser


def _student(conn, sid="STU0001"):
    return AuthUser("U_" + sid, sid.lower(), "student", "S", student_id=sid)


def _admin():
    return AuthUser("U_ADMIN", "admin", "admin", "Administrator")


def _new_teacher(conn, tid, assignments):
    """Create a teacher with specific (subject_id, section) assignments."""
    conn.execute("INSERT INTO teachers(teacher_id, full_name, email, department) VALUES (?,?,?,?)",
                 (tid, "Test " + tid, tid + "@x.edu", "DS"))
    for subj, sec in assignments:
        conn.execute("INSERT INTO teaching_assignments(teacher_id, subject_id, section, academic_year) VALUES (?,?,?,?)",
                     (tid, subj, sec, "2024-25"))
    conn.commit()
    return AuthUser("U_" + tid, tid.lower(), "teacher", "T", teacher_id=tid)


def _section(conn, sid):
    return conn.execute("SELECT section FROM students WHERE student_id=?", (sid,)).fetchone()[0]


def test_student_sees_only_self(conn):
    me = _student(conn, "STU0001")
    assert access.can_view_student(conn, me, "STU0001")
    assert not access.can_view_student(conn, me, "STU0002")
    assert access.accessible_student_ids(conn, me) == ["STU0001"]
    with pytest.raises(AccessDeniedError):
        access.require_student_access(conn, me, "STU0002")


def test_student_cannot_claim_other_id_through_odd_values(conn):
    me = _student(conn)
    for bad in ("", None, "STU0002' OR '1'='1", "stu0002", "STU0002 "):
        assert not access.can_view_student(conn, me, bad)  # type: ignore[arg-type]


def test_teacher_limited_to_assigned_sections(conn):
    subject = conn.execute("SELECT subject_id FROM teaching_assignments LIMIT 1").fetchone()[0]
    teacher = _new_teacher(conn, "TCHX1", [(subject, "A")])
    a_students = [r[0] for r in conn.execute("SELECT student_id FROM students WHERE section='A'")]
    b_students = [r[0] for r in conn.execute("SELECT student_id FROM students WHERE section='B'")]
    assert sorted(access.accessible_student_ids(conn, teacher)) == sorted(a_students)
    assert all(access.can_view_student(conn, teacher, s) for s in a_students)
    assert not any(access.can_view_student(conn, teacher, s) for s in b_students)
    with pytest.raises(AccessDeniedError):
        access.require_student_access(conn, teacher, b_students[0])


def test_teacher_without_assignments_sees_nobody(conn):
    teacher = _new_teacher(conn, "TCHX2", [])
    assert access.accessible_student_ids(conn, teacher) == []
    assert not access.can_view_student(conn, teacher, "STU0001")


def test_teacher_cannot_see_inactive_student(conn):
    subject = conn.execute("SELECT subject_id FROM teaching_assignments LIMIT 1").fetchone()[0]
    teacher = _new_teacher(conn, "TCHX3", [(subject, "A"), (subject, "B")])
    assert access.can_view_student(conn, teacher, "STU0001")
    conn.execute("UPDATE students SET is_active=0 WHERE student_id='STU0001'")
    conn.commit()
    assert not access.can_view_student(conn, teacher, "STU0001")


def test_admin_sees_everyone(conn):
    assert len(access.accessible_student_ids(conn, _admin())) == 100
    assert access.can_view_student(conn, _admin(), "STU0050")
    assert not access.can_view_student(conn, _admin(), "STU9999")


def test_unknown_role_or_missing_link_gets_nothing(conn):
    ghost = AuthUser("U_X", "x", "teacher", "X")          # teacher without teacher_id
    odd = AuthUser("U_Y", "y", "parent", "Y")              # not a real role
    for u in (ghost, odd):
        assert access.accessible_student_ids(conn, u) == []
        assert not access.can_view_student(conn, u, "STU0001")


def test_manage_subject_section_and_feedback_permissions(conn):
    subject = conn.execute("SELECT subject_id FROM teaching_assignments LIMIT 1").fetchone()[0]
    other = conn.execute("SELECT subject_id FROM subjects WHERE subject_id<>? LIMIT 1", (subject,)).fetchone()[0]
    teacher = _new_teacher(conn, "TCHX4", [(subject, "A")])
    a_student = conn.execute("SELECT student_id FROM students WHERE section='A' LIMIT 1").fetchone()[0]
    b_student = conn.execute("SELECT student_id FROM students WHERE section='B' LIMIT 1").fetchone()[0]

    assert access.can_manage_subject_section(conn, teacher, subject, "A")
    assert not access.can_manage_subject_section(conn, teacher, subject, "B")
    assert not access.can_manage_subject_section(conn, teacher, other, "A")
    assert access.teacher_assignments(conn, teacher) == [(subject, "A")]

    assert access.can_submit_feedback(conn, teacher, a_student, subject)
    assert not access.can_submit_feedback(conn, teacher, b_student, subject)   # other section
    assert not access.can_submit_feedback(conn, teacher, a_student, other)     # subject not taught
    assert not access.can_submit_feedback(conn, _student(conn), a_student, subject)
    assert not access.can_submit_feedback(conn, _admin(), a_student, subject)  # admins do not author feedback


def test_students_cannot_manage_anything(conn):
    me = _student(conn)
    assert not access.can_manage_subject_section(conn, me, "ANY", "A")
    assert access.teacher_assignments(conn, me) == []
