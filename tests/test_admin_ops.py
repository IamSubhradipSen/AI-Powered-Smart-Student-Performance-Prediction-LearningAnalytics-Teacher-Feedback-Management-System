import pytest

from src.authentication import service
from src.authentication.access import AccessDeniedError
from src.database import backup as bk
from src.services import admin_ops as ops
from tests.conftest import make_user


def test_create_student_and_first_login_forces_password_change(conn):
    admin = make_user("admin")
    sid, temp = ops.create_student(conn, admin, "Asha Rao", "asha@example.edu", "24NEW001", "B.Tech Data Science", "A", 2025, 1, "asha.rao")
    assert sid == "STU0101"
    assert conn.execute("SELECT COUNT(*) FROM enrollments WHERE student_id=?", (sid,)).fetchone()[0] == 10   # the 10 semester-1 courses only
    user = service.authenticate(conn, "asha.rao", temp)
    assert user.student_id == sid and user.must_change_password is True
    service.change_password(conn, user, temp, "Brand#New1234", "Brand#New1234")
    assert service.authenticate(conn, "asha.rao", "Brand#New1234").must_change_password is False


def test_create_teacher_and_account(conn):
    admin = make_user("admin")
    tid, temp = ops.create_teacher(conn, admin, "Dr. New Teacher", "new.teacher@example.edu", "SCOPE", "new.teacher")
    assert tid.startswith("TCH") and service.authenticate(conn, "new.teacher", temp).teacher_id == tid


@pytest.mark.parametrize("kwargs", [
    dict(full_name="A", email="a@b.co", roll_number="R1", section="A", username="user1"),
    dict(full_name="Valid Name", email="not-an-email", roll_number="R1", section="A", username="user1"),
    dict(full_name="Valid Name", email="v@b.co", roll_number="", section="A", username="user1"),
    dict(full_name="Valid Name", email="v@b.co", roll_number="R1", section="Z", username="user1"),
    dict(full_name="Valid Name", email="v@b.co", roll_number="R1", section="A", username="bad name!"),
])
def test_create_student_validation(conn, kwargs):
    with pytest.raises(ops.AdminError):
        ops.create_student(conn, make_user("admin"), kwargs["full_name"], kwargs["email"], kwargs["roll_number"], "B.Tech", kwargs["section"], 2025, 1, kwargs["username"])


def test_duplicates_rejected(conn):
    admin = make_user("admin")
    row = conn.execute("SELECT roll_number, email FROM students LIMIT 1").fetchone()
    with pytest.raises(ops.AdminError):
        ops.create_student(conn, admin, "Dup Student", row["email"], "NEWROLL", "B.Tech", "A", 2025, 1, "dupuser")
    with pytest.raises(ops.AdminError):
        ops.create_student(conn, admin, "Dup Student", "unique@x.edu", "NEWROLL", "B.Tech", "A", 2025, 1, "student001")   # username taken


def test_non_admin_cannot_use_any_admin_operation(conn):
    for user in (make_user("student"), make_user("teacher")):
        with pytest.raises(AccessDeniedError):
            ops.create_teacher(conn, user, "X Y", "xy@x.edu", "SCOPE", "xyuser")
        with pytest.raises(AccessDeniedError):
            ops.reset_password(conn, user, "U_STU0002")
        with pytest.raises(AccessDeniedError):
            ops.set_account_active(conn, user, "U_STU0002", False)
        with pytest.raises(AccessDeniedError):
            ops.list_accounts(conn, user)
        with pytest.raises(AccessDeniedError):
            ops.update_setting(conn, user, "risk_high_sgpa_below", "5")


def test_deactivate_reactivate_and_self_protection(conn):
    admin = make_user("admin")
    ops.set_account_active(conn, admin, "U_STU0002", False)
    with pytest.raises(service.AuthenticationError):
        service.authenticate(conn, "student002", "Student@123")
    ops.set_account_active(conn, admin, "U_STU0002", True)
    assert service.authenticate(conn, "student002", "Student@123")
    with pytest.raises(ops.AdminError):
        ops.set_account_active(conn, admin, admin.user_id, False)


def test_reset_password_gives_temp_and_forces_change(conn):
    temp = ops.reset_password(conn, make_user("admin"), "U_STU0003")
    with pytest.raises(service.AuthenticationError):
        service.authenticate(conn, "student003", "Student@123")
    assert service.authenticate(conn, "student003", temp).must_change_password is True


def test_assignment_and_enrolment_and_settings(conn):
    admin = make_user("admin")
    subj = conn.execute("SELECT subject_id FROM subjects LIMIT 1").fetchone()[0]
    with pytest.raises(ops.AdminError):
        ops.assign_teacher(conn, admin, "TCH001", subj, "A", "2024-25")            # already has a teacher that year
    ops.assign_teacher(conn, admin, "TCH001", subj, "C", "2024-25")
    assert conn.execute("SELECT COUNT(*) FROM teaching_assignments WHERE subject_id=? AND section='C'", (subj,)).fetchone()[0] == 1
    assert ops.enroll_section(conn, admin, subj, "A") == 0                         # all already enrolled
    ops.update_setting(conn, admin, "risk_high_sgpa_below", "5.5")
    with pytest.raises(ops.AdminError):
        ops.update_setting(conn, admin, "risk_high_sgpa_below", "8")                # must stay below the moderate threshold
    with pytest.raises(ops.AdminError):
        ops.update_setting(conn, admin, "attendance_warning_pct", "abc")
    names = ops.create_semester(conn, admin, "Semester 9")
    assert names == 9
    with pytest.raises(ops.AdminError):
        ops.create_semester(conn, admin, "Semester 9")


def test_actions_are_audited(conn):
    admin = make_user("admin")
    ops.reset_password(conn, admin, "U_STU0004")
    ops.set_account_active(conn, admin, "U_STU0004", False)
    actions = {r[0] for r in conn.execute("SELECT action FROM audit_log WHERE actor_user_id='U_ADMIN'")}
    assert {"password_reset_by_admin", "account_deactivated"} <= actions


def test_backup_restore_roundtrip_and_permissions(db_path, tmp_path):
    admin, student = make_user("admin"), make_user("student")
    with pytest.raises(AccessDeniedError):
        bk.create_backup(student, db_path=db_path, backup_dir=tmp_path / "b")
    path = bk.create_backup(admin, "test", db_path, tmp_path / "b")
    assert path.exists() and bk.list_backups(tmp_path / "b") == [path]
    import sqlite3
    c = sqlite3.connect(db_path); c.execute("DELETE FROM feedback_items"); c.commit(); c.close()
    bk.restore_backup(admin, path, db_path, tmp_path / "b")
    c = sqlite3.connect(db_path)
    assert c.execute("SELECT COUNT(*) FROM feedback_items").fetchone()[0] > 0
    c.close()
    assert len(bk.list_backups(tmp_path / "b")) == 2                                 # + safety backup
    bad = tmp_path / "junk.db"; bad.write_bytes(b"not a database")
    with pytest.raises(Exception):
        bk.restore_backup(admin, bad, db_path, tmp_path / "b")
