"""Student: marks, grades, internal assessment breakdown, semester results."""
from __future__ import annotations

import streamlit as st

from app import auth, ui
from src.analytics import charts
from src.reports import export as E
from src.services import academics

user = auth.require_role("student")
sid = user.student_id
dark = ui.dark_mode()
ui.header("Academic performance", "Subject-wise marks, grades, SGPA and CGPA")

with ui.db() as conn:
    results = academics.subject_results(conn, user, sid)
    sems = academics.semester_results(conn, user, sid)
    comps = academics.component_scores(conn, user, sid)
if results.empty:
    ui.empty_state("No results recorded yet.")
    st.stop()

sem = ui.semester_picker(sorted(results["semester_id"].unique().tolist()), key="acad_sem")
cur = results[results["semester_id"] == sem]
row = sems[sems["semester_id"] == sem].iloc[0]
ui.metric_row([("SGPA", f"{row['sgpa']:.2f}", f"semester {sem}"), ("CGPA", f"{row['cgpa']:.2f}", "up to this semester"),
               ("Credits earned", f"{row['credits_earned']:g}", "passed subjects"), ("Average marks", f"{cur['total_marks'].mean():.1f}", "this semester")])
st.write("")
tab1, tab2, tab3 = st.tabs(["Subject marks", "Internal assessments", "Semester history"])
with tab1:
    show = cur.rename(columns={"subject_code": "Code", "subject_name": "Subject", "credits": "Credits", "internal_total": "Internal (/60)",
                               "final_exam_marks": "Final exam (/100)", "final_scaled": "Final scaled (/40)", "total_marks": "Total (/100)",
                               "grade": "Grade", "grade_point": "Grade point"})
    ui.show_df(show[["Code", "Subject", "Credits", "Internal (/60)", "Final exam (/100)", "Final scaled (/40)", "Total (/100)", "Grade", "Grade point"]])
    ui.show_fig(charts.marks_distribution(cur, dark=dark), key="a_dist")
with tab2:
    c = comps[comps["semester_id"] == sem]
    if c.empty:
        ui.empty_state("No assessment scores recorded.")
    else:
        wide = c.pivot_table(index="subject_name", columns="component_name", values="marks_obtained", aggfunc="first").reset_index()
        ui.show_df(wide.rename(columns={"subject_name": "Subject"}))
        ui.show_fig(charts.internal_assessment_comparison(c, dark), key="a_int")
with tab3:
    ui.show_fig(charts.cgpa_progression(sems, dark), key="a_prog")
    ui.show_df(sems.rename(columns={"semester_id": "Semester", "sgpa": "SGPA", "cgpa": "CGPA", "credits_earned": "Credits earned"}))
st.markdown("#### Download my report")
with ui.db() as conn:
    md, tables = E.student_report(conn, user, sid, int(sem))
ui.downloads(f"my_report_semester_{sem}", tables, md, user, key="acad_dl")
