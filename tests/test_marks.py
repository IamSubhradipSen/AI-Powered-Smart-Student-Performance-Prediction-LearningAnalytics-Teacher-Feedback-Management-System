import pytest

from src.authentication.access import AccessDeniedError
from src.services import academics, admin_ops, marks
from tests.conftest import make_user


def _case(conn):
    row = conn.execute("SELECT teacher_id, subject_id, section FROM teaching_assignments LIMIT 1").fetchone()
    return make_user("teacher", teacher_id=row["teacher_id"]), row["subject_id"], row["section"]


def _first_row(conn, t, subject, section):
    grid = marks.marks_grid(conn, t, subject, section)
    return grid, grid.iloc[0].to_dict()


def test_valid_marks_update_totals_grade_sgpa_and_cgpa(conn):
    t, subject, section = _case(conn)
    grid, row = _first_row(conn, t, subject, section)
    comps = marks.components_for_subject(conn, subject)
    for c in comps.itertuples():
        row[c.component_name] = float(c.max_marks)              # full internal marks
    row["Final exam (/100)"] = 100.0
    assert marks.save_marks(conn, t, subject, section, [row]) == 1
    r = conn.execute("SELECT * FROM subject_results WHERE student_id=? AND subject_id=?", (row["student_id"], subject)).fetchone()
    assert r["internal_total"] == 60.0 and r["total_marks"] == 100.0 and r["grade"] == "S" and r["grade_point"] == 10
    sem = conn.execute("SELECT semester_id FROM subjects WHERE subject_id=?", (subject,)).fetchone()[0]
    sr = conn.execute("SELECT sgpa FROM semester_results WHERE student_id=? AND semester_id=?", (row["student_id"], sem)).fetchone()
    gps = [x[0] for x in conn.execute("SELECT grade_point FROM subject_results WHERE student_id=? AND semester_id=?", (row["student_id"], sem))]
    assert abs(sr["sgpa"] - sum(gps) / len(gps)) < 0.011
    assert conn.execute("SELECT 1 FROM audit_log WHERE action='marks_saved'").fetchone()


@pytest.mark.parametrize("field,value", [("Final exam (/100)", 101), ("Final exam (/100)", -1), ("Final exam (/100)", "abc"), ("Final exam (/100)", None), ("Internal 1", 16)])
def test_invalid_marks_are_rejected_and_nothing_is_saved(conn, field, value):
    t, subject, section = _case(conn)
    grid, row = _first_row(conn, t, subject, section)
    before = conn.execute("SELECT total_marks FROM subject_results WHERE student_id=? AND subject_id=?", (row["student_id"], subject)).fetchone()[0]
    row[field] = value
    with pytest.raises(marks.ValidationFailed):
        marks.save_marks(conn, t, subject, section, [row])
    after = conn.execute("SELECT total_marks FROM subject_results WHERE student_id=? AND subject_id=?", (row["student_id"], subject)).fetchone()[0]
    assert before == after


def test_one_bad_row_blocks_the_whole_batch(conn):
    t, subject, section = _case(conn)
    grid, _ = _first_row(conn, t, subject, section)
    rows = grid.head(2).to_dict("records")
    rows[0]["Final exam (/100)"] = 0.0
    rows[1]["Final exam (/100)"] = 500.0
    snap = conn.execute("SELECT SUM(total_marks) FROM subject_results").fetchone()[0]
    with pytest.raises(marks.ValidationFailed):
        marks.save_marks(conn, t, subject, section, rows)
    assert conn.execute("SELECT SUM(total_marks) FROM subject_results").fetchone()[0] == snap


def test_teacher_cannot_edit_unassigned_subject_or_section(conn):
    t, subject, section = _case(conn)
    other = conn.execute("SELECT subject_id FROM subjects WHERE subject_id NOT IN (SELECT subject_id FROM teaching_assignments WHERE teacher_id=?) LIMIT 1", (t.teacher_id,)).fetchone()[0]
    with pytest.raises(AccessDeniedError):
        marks.marks_grid(conn, t, other, section)
    with pytest.raises(AccessDeniedError):
        marks.save_marks(conn, t, other, section, [])
    with pytest.raises(AccessDeniedError):
        marks.save_marks(conn, make_user("student"), subject, section, [])


def test_student_not_in_section_rejected(conn):
    t, subject, section = _case(conn)
    grid, row = _first_row(conn, t, subject, section)
    other_sec = "B" if section == "A" else "A"
    row["student_id"] = conn.execute("SELECT student_id FROM students WHERE section=? LIMIT 1", (other_sec,)).fetchone()[0]
    with pytest.raises(marks.ValidationFailed):
        marks.save_marks(conn, t, subject, section, [row])


def test_attendance_validation_and_save(conn):
    t, subject, section = _case(conn)
    g = marks.attendance_grid(conn, t, subject, section)
    sid = g.iloc[0]["student_id"]
    with pytest.raises(marks.ValidationFailed):
        marks.save_attendance(conn, t, subject, section, [{"student_id": sid, "classes_held": 40, "classes_attended": 41}])
    with pytest.raises(marks.ValidationFailed):
        marks.save_attendance(conn, t, subject, section, [{"student_id": sid, "classes_held": 0, "classes_attended": 0}])
    with pytest.raises(marks.ValidationFailed):
        marks.save_attendance(conn, t, subject, section, [{"student_id": sid, "classes_held": 40.5, "classes_attended": 30}])
    marks.save_attendance(conn, t, subject, section, [{"student_id": sid, "classes_held": 40, "classes_attended": 30}])
    a = conn.execute("SELECT * FROM attendance WHERE student_id=? AND subject_id=?", (sid, subject)).fetchone()
    assert (a["classes_held"], a["classes_attended"]) == (40, 30)
    log = conn.execute("SELECT SUM(classes_held), SUM(classes_attended) FROM attendance_log WHERE student_id=? AND subject_id=?", (sid, subject)).fetchone()
    assert tuple(log) == (40, 30)


def test_template_change_blocked_when_scores_exist_and_allowed_for_new_subject(conn):
    admin = make_user("admin")
    row = conn.execute("SELECT subject_id, template_id FROM subjects LIMIT 1").fetchone()
    other = "B" if row["template_id"] != "B" else "A"
    with pytest.raises(admin_ops.AdminError):
        admin_ops.change_subject_template(conn, admin, row["subject_id"], other)
    sid = admin_ops.create_subject(conn, admin, "TST101", "Test Subject", 1, 3, "C", "DC", "Theory")
    comps = marks.components_for_subject(conn, sid)
    assert comps["max_marks"].sum() == 60 and list(comps["component_name"]) == ["Internal 1", "Internal 2", "DA 1", "DA 2", "Quiz 1"]
    admin_ops.change_subject_template(conn, admin, sid, "B")            # no scores yet -> allowed
    comps = marks.components_for_subject(conn, sid)
    assert comps["max_marks"].sum() == 60 and list(comps["component_name"])[2:] == ["Quiz 1", "Quiz 2", "Quiz 3"]


def test_all_existing_subjects_total_60_and_have_valid_templates(conn):
    assert conn.execute("SELECT COUNT(*) FROM (SELECT subject_id FROM assessment_components GROUP BY subject_id HAVING SUM(max_marks)<>60)").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM subjects WHERE template_id IS NULL").fetchone()[0] == 0
