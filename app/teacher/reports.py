"""Teacher: class and student reports with CSV / Excel / PDF export."""
from __future__ import annotations

import streamlit as st

from app import auth, components, ui
from src.reports import export as E
from src.services import academics

user = auth.require_role("teacher")
ui.header("Reports & exports", "Generate class or student reports and download them")
ui.ensure_ml()
kind = st.radio("Report type", ["Class report", "Student report"], horizontal=True)
section = st.selectbox("Section", components.section_options(user))
with ui.db() as conn:
    sems = academics.cohort_semester_results(conn, user, section)["semester_id"].unique().tolist()
if not sems:
    ui.empty_state("No data in scope.")
    st.stop()
sem = st.selectbox("Semester", sorted(sems), index=len(sems) - 1, format_func=lambda s: f"Semester {s}")
if kind == "Class report":
    with ui.db() as conn:
        md, tables = E.class_report(conn, user, None if section == "All" else section, int(sem))
    st.markdown(md)
    ui.downloads(f"class_report_{section}_sem{sem}", tables, md, user, key="rep_cls")
else:
    with ui.db() as conn:
        students = academics.cohort_students(conn, user, section)
    sid = st.selectbox("Student", students["student_id"].tolist(), format_func=lambda i: f"{i} - {students.set_index('student_id').loc[i, 'full_name']}")
    with ui.db() as conn:
        md, tables = E.student_report(conn, user, sid, int(sem))
    st.markdown(md)
    ui.downloads(f"student_report_{sid}_sem{sem}", tables, md, user, key="rep_stu")
