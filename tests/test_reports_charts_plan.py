import io

import pandas as pd
import pytest
from openpyxl import load_workbook

from src.analytics import charts
from src.authentication.access import AccessDeniedError
from src.recommendations import study_plan
from src.reports import export as E
from src.services import academics
from tests.conftest import make_user


def test_csv_xlsx_pdf_exports_are_valid(tconn):
    me = make_user("student")
    md, tables = E.student_report(tconn, me, "STU0001", 8)
    assert E.to_csv_bytes(tables["Semester results"]).startswith(b"\xef\xbb\xbf")
    wb = load_workbook(io.BytesIO(E.to_xlsx_bytes(tables)))
    assert "Semester results" in wb.sheetnames and wb["Semester results"].max_row == 9
    pdf = E.to_pdf_bytes("Student report", md, tables)
    assert pdf.startswith(b"%PDF") and len(pdf) > 2000
    assert E.to_pdf_bytes("Empty", "text", {}).startswith(b"%PDF")
    assert load_workbook(io.BytesIO(E.to_xlsx_bytes({"x/y": pd.DataFrame()}))).sheetnames == ["x-y"]


def test_report_permissions(tconn):
    with pytest.raises(AccessDeniedError):
        E.student_report(tconn, make_user("student"), "STU0002")
    with pytest.raises(AccessDeniedError):
        E.class_report(tconn, make_user("student"), "A", 8)
    md, tables = E.class_report(tconn, make_user("teacher"), "A", 8)
    assert "Class performance report" in md and "Subject performance" in tables


def test_export_is_audit_logged(tconn):
    E.log_export(tconn, make_user("admin"), "subject_results", "csv")
    assert tconn.execute("SELECT 1 FROM audit_log WHERE action='data_exported'").fetchone()


def test_every_chart_renders_with_data_and_with_none(tconn):
    admin = make_user("admin")
    res = academics.cohort_subject_results(tconn, admin, "A", 8)
    sem = academics.cohort_semester_results(tconn, admin, "A")
    comps = academics.cohort_component_scores(tconn, admin, "A", 8)
    empty = pd.DataFrame()
    figs = [charts.marks_distribution(res), charts.marks_distribution(empty), charts.attendance_distribution(res), charts.attendance_distribution(empty),
            charts.grade_distribution(res), charts.grade_distribution(empty), charts.cgpa_progression(sem[sem.student_id == "STU0001"]), charts.cgpa_progression(empty),
            charts.semester_comparison(sem), charts.semester_comparison(empty), charts.subject_comparison(res), charts.subject_comparison(empty),
            charts.risk_distribution({"Low": 3, "High": 1}), charts.risk_distribution({}), charts.class_heatmap(res), charts.class_heatmap(empty),
            charts.internal_assessment_comparison(comps), charts.internal_assessment_comparison(empty), charts.subject_semester_heatmap(academics.cohort_subject_results(tconn, admin, "A")),
            charts.attendance_vs_marks(res)[0], charts.attendance_vs_marks(empty)[0], charts.confusion_matrix_fig([[1, 0, 0], [0, 1, 0], [0, 0, 1]], ["Low", "Moderate", "High"]),
            charts.attendance_trend(academics.attendance_trend(tconn, admin, "STU0001", 8)), charts.gauge(7.2, "CGPA")]
    for f in figs:
        assert f.to_json()
    dark = charts.marks_distribution(res, dark=True)
    assert dark.layout.template.layout.paper_bgcolor is not None
    assert charts.diagnostic_notes(res) and charts.prescriptive_actions(res)


def test_weak_subjects_are_ranked_and_plan_distributes_hours(tconn):
    me = make_user("student")
    weak = study_plan.weak_subjects(tconn, me, "STU0001")
    assert weak["weakness"].is_monotonic_decreasing and len(weak) == 4
    plan = study_plan.build_plan(weak, 14)
    assert abs(sum(t["hours"] for t in plan) - 14) < 1.0
    assert {t["day_of_week"] for t in plan} <= set(range(7)) and all(t["hours"] > 0 for t in plan)
    top = weak.iloc[0]["subject_id"]
    assert sum(t["hours"] for t in plan if t["subject_id"] == top) >= sum(t["hours"] for t in plan if t["subject_id"] == weak.iloc[-1]["subject_id"])
    assert study_plan.build_plan(pd.DataFrame()) == []


def test_study_plan_persistence_and_goal_tracking(tconn):
    me = make_user("student")
    plan = study_plan.build_plan(study_plan.weak_subjects(tconn, me, "STU0001"), 10)
    study_plan.save_plan(tconn, me, "STU0001", plan, "w")
    meta, tasks = study_plan.latest_plan(tconn, me, "STU0001")
    assert len(tasks) == len(plan) and tasks["is_done"].sum() == 0
    tid = int(tasks.iloc[0]["task_id"])
    study_plan.set_task_done(tconn, me, tid, True)
    assert study_plan.latest_plan(tconn, me, "STU0001")[1]["is_done"].sum() == 1
    with pytest.raises(PermissionError):
        study_plan.set_task_done(tconn, make_user("student", student_id="STU0002"), tid, True)
    with pytest.raises(PermissionError):
        study_plan.save_plan(tconn, make_user("teacher"), "STU0001", plan)      # teachers cannot save a student's plan
    with pytest.raises(AccessDeniedError):
        study_plan.latest_plan(tconn, make_user("student", student_id="STU0002"), "STU0001")
