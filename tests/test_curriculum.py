import pytest

from src.database import curriculum_data as D
from src.services import admin_ops, curriculum
from src.authentication.access import AccessDeniedError
from tests.conftest import make_user


def test_catalogue_matches_the_curriculum_report():
    codes = [c[0] for c in D.CATALOGUE]
    assert len(codes) == len(set(codes)) == 152
    fc = sum(c[5] for c in D.CATALOGUE if c[2] == "FC")
    assert fc == 53 and sum(c[5] for c in D.CATALOGUE if c[2] == "DLES") == 12 and sum(c[5] for c in D.CATALOGUE if c[2] == "DC") == 47
    assert sum(c[5] for c in D.CATALOGUE if c[2] == "NGCR") == 11
    assert sum(v[1] for v in D.CATEGORIES.values()) == 162                      # total programme credits


def test_plan_places_each_course_once_and_meets_category_limits(conn):
    placed = [c for cs in D.PLAN.values() for c in cs]
    assert len(placed) == len(set(placed)) == conn.execute("SELECT COUNT(*) FROM subjects").fetchone()[0] == 68
    assert curriculum.validate_plan(conn) == []
    cats = curriculum.category_summary(conn).set_index("category")
    for name in ("FC", "DLES", "DC", "SPE", "PI", "OE"):
        assert cats.loc[name, "required"] <= cats.loc[name, "planned"] <= cats.loc[name, "maximum"]
    assert cats["planned"].sum() == 162 and (cats["status"] == "OK").all()
    assert sorted(curriculum.semester_plan(conn)["semester"]) == list(range(1, 9))


def test_plan_violations_are_detected(conn):
    conn.execute("UPDATE subjects SET credits = credits + 5 WHERE subject_id = (SELECT subject_id FROM subjects WHERE category='OE' LIMIT 1)")
    conn.commit()
    assert any("OE" in p and "exceeds" in p for p in curriculum.validate_plan(conn))
    conn.execute("UPDATE subjects SET credits = 0.5 WHERE category='SPE'")
    conn.commit()
    assert any("SPE" in p and "below" in p for p in curriculum.validate_plan(conn))


def test_sensible_prerequisite_order_and_lab_pairs(conn):
    sem = {r[0]: r[1] for r in conn.execute("SELECT subject_code, semester_id FROM subjects")}
    for before, after in [("BMAT101L", "BMAT102L"), ("BCSE101E", "BCSE202L"), ("BCSE202L", "BCSE204L"), ("BMAT202L", "BCSE209L"), ("BCSE209L", "BCSE332L"),
                          ("BCSE304L", "BCSE307L"), ("BCSE308L", "BCSE309L"), ("BCSE302L", "BCSE208L"), ("BCSE497J", "BCSE498J")]:
        assert sem[before] < sem[after], (before, after)
    for theory in [c for c in sem if c.endswith("L") and c[:-1] + "P" in sem]:
        assert sem[theory] == sem[theory[:-1] + "P"], theory                     # theory and its lab run together


def test_non_graded_requirements_are_not_graded_subjects(conn):
    assert conn.execute("SELECT COUNT(*) FROM subjects WHERE category IN ('NGCR','BC')").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM curriculum_courses WHERE category='NGCR'").fetchone()[0] == 6


def test_each_subject_section_has_one_teacher_and_sections_have_separate_teams(conn):
    assert conn.execute("SELECT COUNT(*) FROM (SELECT subject_id, section FROM teaching_assignments GROUP BY 1,2 HAVING COUNT(*)<>1)").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM teaching_assignments").fetchone()[0] == 136
    assert conn.execute("SELECT COUNT(*) FROM (SELECT teacher_id FROM teaching_assignments GROUP BY 1 HAVING COUNT(DISTINCT section)>1)").fetchone()[0] == 0


def test_every_student_has_results_for_every_course_and_valid_marks(conn):
    assert conn.execute("SELECT COUNT(*) FROM subject_results").fetchone()[0] == 100 * 68
    assert conn.execute("SELECT COUNT(*) FROM subject_results WHERE final_exam_marks NOT BETWEEN 0 AND 100 OR internal_total NOT BETWEEN 0 AND 60").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM semester_results").fetchone()[0] == 800
    # semester SGPA uses the real (varying) credits
    r = conn.execute("SELECT SUM(grade_point*credits)/SUM(credits), sr.sgpa FROM subject_results x JOIN subjects USING(subject_id) JOIN semester_results sr "
                     "ON sr.student_id=x.student_id AND sr.semester_id=x.semester_id WHERE x.student_id='STU0001' AND x.semester_id=1").fetchone()
    assert abs(r[0] - r[1]) < 0.011


def test_student_credit_progress_and_isolation(conn):
    me = make_user("student")
    p = curriculum.student_credit_progress(conn, me, "STU0001").set_index("category")
    assert p.loc["FC", "required"] == 53 and p.loc["FC", "attempted"] == 53 and 0 < p.loc["FC", "earned"] <= 53
    assert p.loc["NGCR", "attempted"] == 0
    with pytest.raises(AccessDeniedError):
        curriculum.student_credit_progress(conn, me, "STU0002")


def test_create_subject_validates_category_type_and_credits(conn):
    admin = make_user("admin")
    sid = admin_ops.create_subject(conn, admin, "BCSE410L", "Quantum Topics", 8, 1.5, "A", "SPE", "Theory")
    assert conn.execute("SELECT credits, category FROM subjects WHERE subject_id=?", (sid,)).fetchone()[:] == (1.5, "SPE")
    for kwargs in [dict(credits=1.25), dict(credits=0), dict(category="ZZ"), dict(course_type="Magic")]:
        args = dict(code="BCSE411L", name="Another", sem=8, credits=3, tmpl="A", category="DC", course_type="Theory"); args.update(kwargs)
        with pytest.raises(admin_ops.AdminError):
            admin_ops.create_subject(conn, admin, args["code"], args["name"], args["sem"], args["credits"], args["tmpl"], args["category"], args["course_type"])
    with pytest.raises(admin_ops.AdminError):
        admin_ops.create_subject(conn, admin, "bad code", "Another", 8, 3, "A", "DC", "Theory")
