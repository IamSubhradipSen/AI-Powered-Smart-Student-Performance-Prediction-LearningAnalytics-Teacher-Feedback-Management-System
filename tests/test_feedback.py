import pytest

from src.authentication.access import AccessDeniedError
from src.services import academics
from src.services import feedback as fbs
from tests.conftest import make_user


def _teacher_case(conn):
    """A teacher, one subject they teach and a student in that section."""
    row = conn.execute("SELECT teacher_id, subject_id, section FROM teaching_assignments LIMIT 1").fetchone()
    sid = conn.execute("SELECT student_id FROM students WHERE section=? LIMIT 1", (row["section"],)).fetchone()[0]
    t = make_user("teacher", teacher_id=row["teacher_id"])
    return t, sid, row["subject_id"], row["section"]


def _kw(conn, category):
    return [r[0] for r in conn.execute("SELECT keyword_id FROM feedback_keywords WHERE category=? AND is_active=1", (category,))]


def test_keywords_match_specification(conn):
    kws = fbs.list_keywords(conn)
    names = set(kws["keyword"])
    for required in ["Sleeping in class", "Coming late to class", "Always coming late", "Using phone in class", "Talking during class", "Eating in class",
                     "Using phone during class tests", "Actively participating", "Consistently submitting assignments", "Showing improvement",
                     "Good classroom participation", "Consistent academic effort"]:
        assert required in names


def test_submit_feedback_is_stored_permanently_with_metadata(conn):
    t, sid, subj, _ = _teacher_case(conn)
    fid = fbs.submit_feedback(conn, t, sid, subj, _kw(conn, "positive")[:2], "  Good work  ")
    row = conn.execute("SELECT * FROM teacher_feedback WHERE feedback_id=?", (fid,)).fetchone()
    assert row["student_id"] == sid and row["teacher_id"] == t.teacher_id and row["subject_id"] == subj and row["comment"] == "Good work"
    assert row["semester_id"] and row["created_at"] and len(row["created_at"]) >= 19 and row["status"] == "visible"
    assert conn.execute("SELECT COUNT(*) FROM feedback_items WHERE feedback_id=?", (fid,)).fetchone()[0] == 2
    assert conn.execute("SELECT 1 FROM audit_log WHERE action='feedback_submitted'").fetchone()


def test_duplicate_submission_blocked(conn):
    t, sid, subj, _ = _teacher_case(conn)
    ids = _kw(conn, "observation")[:1]
    fbs.submit_feedback(conn, t, sid, subj, ids, "same")
    with pytest.raises(fbs.DuplicateFeedbackError):
        fbs.submit_feedback(conn, t, sid, subj, ids, "same")
    fbs.submit_feedback(conn, t, sid, subj, ids, "different comment")   # a genuinely new entry is fine


def test_validation(conn):
    t, sid, subj, _ = _teacher_case(conn)
    with pytest.raises(fbs.FeedbackError):
        fbs.submit_feedback(conn, t, sid, subj, [], "x")
    with pytest.raises(fbs.FeedbackError):
        fbs.submit_feedback(conn, t, sid, subj, [99999], "x")
    with pytest.raises(fbs.FeedbackError):
        fbs.submit_feedback(conn, t, sid, subj, _kw(conn, "positive")[:1], "x" * 501)


def test_only_authorised_teachers_can_submit(conn):
    t, sid, subj, section = _teacher_case(conn)
    other_sec = "B" if section == "A" else "A"
    other_student = conn.execute("SELECT student_id FROM students WHERE section=? LIMIT 1", (other_sec,)).fetchone()[0]
    only_one = make_user("teacher", teacher_id="TCHX9")
    conn.execute("INSERT INTO teachers(teacher_id, full_name, email, department) VALUES ('TCHX9','X','x@x.edu','SCOPE')")
    conn.execute("INSERT INTO teaching_assignments(teacher_id, subject_id, section, academic_year) VALUES ('TCHX9', ?, ?, '2024-25')", (subj, section))
    conn.commit()
    kw = _kw(conn, "positive")[:1]
    with pytest.raises(AccessDeniedError):
        fbs.submit_feedback(conn, only_one, other_student, subj, kw)              # other section
    with pytest.raises(AccessDeniedError):
        fbs.submit_feedback(conn, make_user("student"), sid, subj, kw)            # student
    with pytest.raises(AccessDeniedError):
        fbs.submit_feedback(conn, make_user("admin"), sid, subj, kw)              # admin


def test_student_sees_own_visible_feedback_only_and_admin_can_hide(conn):
    t, sid, subj, _ = _teacher_case(conn)
    fid = fbs.submit_feedback(conn, t, sid, subj, _kw(conn, "positive")[:1], "visible?")
    me = make_user("student", student_id=sid)
    assert fid in academics.feedback(conn, me, sid)["feedback_id"].tolist()
    fbs.set_feedback_visibility(conn, make_user("admin"), fid, False)
    assert fid not in academics.feedback(conn, me, sid)["feedback_id"].tolist()
    assert fid in academics.feedback(conn, make_user("admin"), sid)["feedback_id"].tolist()   # never deleted
    with pytest.raises(AccessDeniedError):
        fbs.set_feedback_visibility(conn, t, fid, True)
    other = make_user("student", student_id="STU0099") if sid != "STU0099" else make_user("student", student_id="STU0098")
    with pytest.raises(AccessDeniedError):
        academics.feedback(conn, other, sid)


def test_teacher_sees_feedback_from_other_teachers_for_authorised_student(conn):
    t, sid, subj, section = _teacher_case(conn)
    other_t_row = conn.execute("SELECT teacher_id, subject_id FROM teaching_assignments WHERE section=? AND teacher_id<>? LIMIT 1", (section, t.teacher_id)).fetchone()
    other = make_user("teacher", teacher_id=other_t_row["teacher_id"])
    fid = fbs.submit_feedback(conn, other, sid, other_t_row["subject_id"], _kw(conn, "positive")[:1], "from the other teacher")
    assert fid in academics.feedback(conn, t, sid)["feedback_id"].tolist()


def test_feedback_cannot_be_deleted_via_service_api():
    assert not [n for n in dir(fbs) if "delete" in n.lower() or "remove" in n.lower()]
