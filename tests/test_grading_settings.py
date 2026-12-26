import pytest

from src.services import grading
from src.services import settings as cfg


def test_total_marks_formula():
    assert grading.total_marks(45, 80) == 77.0          # 45 + 80*0.4
    assert grading.total_marks(0, 0) == 0.0
    assert grading.total_marks(60, 100) == 100.0
    assert grading.scaled_final(50) == 20.0


def test_sgpa_and_cgpa_are_credit_weighted():
    assert grading.sgpa([(10, 3), (8, 3), (6, 4)]) == 7.8
    assert grading.sgpa([]) == 0.0
    assert grading.cgpa_progression([[(10, 3)], [(6, 3)], [(8, 3)]]) == [10.0, 8.0, 8.0]


def test_grade_lookup_and_boundaries(conn):
    scale = cfg.load_grade_scale(conn)
    assert cfg.grade_for(100, scale).grade == "S" and cfg.grade_for(90, scale).grade == "S"
    assert cfg.grade_for(89.9, scale).grade == "A"
    assert cfg.grade_for(40, scale).grade == "E" and cfg.grade_for(39.9, scale).grade == "F"
    assert cfg.grade_for(0, scale).is_pass is False


def test_scale_reproduces_every_stored_grade_and_total(conn):
    scale = cfg.load_grade_scale(conn)
    for r in conn.execute("SELECT total_marks, grade, grade_point, internal_total, final_exam_marks FROM subject_results"):
        rule = cfg.grade_for(r["total_marks"], scale)
        assert (rule.grade, rule.grade_point) == (r["grade"], r["grade_point"])
        assert abs(grading.total_marks(r["internal_total"], r["final_exam_marks"]) - r["total_marks"]) <= 0.051


def test_recalculation_reproduces_stored_sgpa_cgpa_for_all_students(conn):
    before = {(r[0], r[1]): (r[2], r[3], r[4]) for r in conn.execute("SELECT student_id, semester_id, sgpa, cgpa, credits_earned FROM semester_results")}
    for (sid,) in conn.execute("SELECT student_id FROM students").fetchall():
        grading.recalc_student(conn, sid)
    for r in conn.execute("SELECT student_id, semester_id, sgpa, cgpa, credits_earned FROM semester_results"):
        b = before[(r[0], r[1])]
        assert abs(b[0] - r[2]) <= 0.051 and abs(b[1] - r[3]) <= 0.011 and b[2] == r[4]


def test_risk_categories_use_configurable_thresholds(conn):
    hi, mo = cfg.risk_thresholds(conn)
    assert (hi, mo) == (6.0, 7.0)
    assert cfg.risk_category(5.9, hi, mo) == "High"
    assert cfg.risk_category(6.0, hi, mo) == "Moderate"
    assert cfg.risk_category(7.0, hi, mo) == "Low"
    assert cfg.risk_category(5.9, 5.0, 6.0) == "Moderate"


def test_grade_scale_validation():
    ok = [("A", 50, 10, 1), ("F", 0, 0, 0)]
    assert cfg.validate_grade_scale(ok) == []
    assert cfg.validate_grade_scale([])                                  # empty
    assert cfg.validate_grade_scale([("A", 50, 10, 1)])                  # lowest must be 0
    assert cfg.validate_grade_scale([("A", 50, 5, 1), ("B", 20, 8, 1), ("F", 0, 0, 0)])  # higher marks, lower point
    assert cfg.validate_grade_scale([("A", 50, 10, 1), ("A", 0, 0, 0)])  # duplicate names
    assert cfg.validate_grade_scale([("A", 150, 10, 1), ("F", 0, 0, 0)]) # out of range


def test_save_grade_scale_rejects_invalid_and_keeps_old(conn):
    with pytest.raises(ValueError):
        cfg.save_grade_scale(conn, [("A", 50, 10, 1)], "U_ADMIN")
    assert len(cfg.load_grade_scale(conn)) == 7


def test_unknown_setting_rejected(conn):
    with pytest.raises(KeyError):
        cfg.set_setting(conn, "no_such_setting", "1")
