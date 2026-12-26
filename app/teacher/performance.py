"""Teacher: academic performance of the students in scope."""
from __future__ import annotations

import streamlit as st

from app import auth, components, ui
from src.analytics import charts
from src.services import academics

user = auth.require_role("teacher")
dark = ui.dark_mode()
ui.header("Academic performance", "Marks, internal assessments, semester results and attendance")
c1, c2 = st.columns(2)
section = c1.selectbox("Section", components.section_options(user))
with ui.db() as conn:
    sem_all = academics.cohort_semester_results(conn, user, section)
    if sem_all.empty:
        ui.empty_state("No data in scope.")
        st.stop()
    sem = c2.selectbox("Semester", sorted(sem_all["semester_id"].unique().tolist()), index=len(sem_all["semester_id"].unique()) - 1, format_func=lambda s: f"Semester {s}")
    res = academics.cohort_subject_results(conn, user, section, sem)
    comps = academics.cohort_component_scores(conn, user, section, sem)
tabs = st.tabs(["Student-wise marks", "Subject-wise", "Internal assessments", "Semester results", "Attendance", "SGPA/CGPA trend"])
with tabs[0]:
    wide = res.pivot_table(index=["student_id", "full_name", "section"], columns="subject_code", values="total_marks", aggfunc="first").reset_index()
    wide["Average"] = wide.drop(columns=["student_id", "full_name", "section"]).mean(axis=1).round(1)
    ui.show_df(wide.rename(columns={"student_id": "ID", "full_name": "Name", "section": "Sec"}).sort_values("Average"), height=420)
with tabs[1]:
    stats = res.groupby(["subject_code", "subject_name"]).agg(students=("student_id", "nunique"), average=("total_marks", "mean"), highest=("total_marks", "max"),
                                                              lowest=("total_marks", "min"), fail_rate_pct=("grade", lambda s: (s == "F").mean() * 100)).round(1).reset_index()
    ui.show_df(stats)
    ui.show_fig(charts.subject_comparison(res, dark), key="p_subj")
with tabs[2]:
    ui.show_fig(charts.internal_assessment_comparison(comps, dark), key="p_int")
    pivot = comps.assign(pct=lambda d: d["marks_obtained"] / d["max_marks"] * 100).pivot_table(index="subject_code", columns="component_name", values="pct", aggfunc="mean").round(1).reset_index()
    ui.show_df(pivot)
with tabs[3]:
    ui.show_df(sem_all[sem_all["semester_id"] == sem][["student_id", "full_name", "section", "sgpa", "cgpa", "credits_earned"]].sort_values("sgpa"))
    ui.show_fig(charts.semester_comparison(sem_all, dark), key="p_sem")
with tabs[4]:
    per = res.groupby(["student_id", "full_name"])["attendance_pct"].mean().round(1).reset_index().sort_values("attendance_pct")
    ui.show_df(per.rename(columns={"attendance_pct": "Avg attendance %"}), height=320)
    ui.show_fig(charts.attendance_distribution(res, dark=dark), key="p_att")
with tabs[5]:
    ids = sem_all.drop_duplicates("student_id")
    pick = st.selectbox("Student", ids["student_id"].tolist(), format_func=lambda i: f"{i} - {ids.set_index('student_id').loc[i, 'full_name']}")
    with ui.db() as conn:
        ui.show_fig(charts.cgpa_progression(academics.semester_results(conn, user, pick), dark), key="p_trend")
