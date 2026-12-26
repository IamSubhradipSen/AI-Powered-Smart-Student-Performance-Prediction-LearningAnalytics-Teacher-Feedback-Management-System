"""Admin: subjects, teaching assignments and enrolments."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app import auth, ui
from src.services import academics, admin_ops as ops

user = auth.require_role("admin")
ui.header("Subjects & assignments", "Create subjects, assign teachers to subjects and sections, enrol students")
tabs = st.tabs(["Subjects", "Create subject", "Teacher assignments", "Enrolment"])
with ui.db() as conn:
    subjects = pd.read_sql_query("SELECT subject_id, subject_code, subject_name, semester_id, credits, category, course_type, template_id FROM subjects ORDER BY semester_id, subject_code", conn)
    sems = academics.semesters(conn)
    teachers = pd.read_sql_query("SELECT teacher_id, full_name FROM teachers WHERE is_active=1 ORDER BY teacher_id", conn)
    assigns = pd.read_sql_query("SELECT a.assignment_id, a.teacher_id, t.full_name, a.subject_id, s.subject_name, a.section, a.academic_year FROM teaching_assignments a "
                                "JOIN teachers t USING(teacher_id) JOIN subjects s USING(subject_id) ORDER BY s.semester_id, a.subject_id, a.section", conn)
    templates = pd.read_sql_query("SELECT template_id, description FROM assessment_templates", conn)
with tabs[0]:
    ui.show_df(subjects, height=420)
with tabs[1]:
    with st.form("new_subject"):
        c1, c2 = st.columns(2)
        code = c1.text_input("Subject code (e.g. DSC301)", max_chars=10)
        name = c2.text_input("Subject name", max_chars=80)
        c3, c4, c5 = st.columns(3)
        sem = c3.selectbox("Semester", sems["semester_id"].tolist(), format_func=lambda s: f"Semester {s}")
        credits = c4.number_input("Credits", 0.5, 14.0, 3.0, 0.5)
        tmpl = c5.selectbox("Assessment template", templates["template_id"].tolist(), format_func=lambda t: f"{t} - {templates.set_index('template_id').loc[t, 'description']}")
        c6, c7 = st.columns(2)
        category = c6.selectbox("Category", ["FC", "DLES", "DC", "SPE", "PI", "OE"], index=2)
        ctype = c7.selectbox("Course type", ops.COURSE_TYPES)
        ok = st.form_submit_button("Create subject", type="primary")
    if ok:
        try:
            with ui.db() as conn:
                sid = ops.create_subject(conn, user, code, name, int(sem), float(credits), tmpl, category, ctype)
            st.success(f"Subject {sid} created with 60 internal marks (Internal 1 + 2 = 30, template {tmpl} = 30).")
        except ops.AdminError as exc:
            st.error(str(exc))
with tabs[2]:
    ui.show_df(assigns.drop(columns=["assignment_id"]), height=300)
    st.markdown("**Add assignment**")
    c1, c2, c3, c4 = st.columns(4)
    t = c1.selectbox("Teacher", teachers["teacher_id"].tolist(), format_func=lambda i: f"{i} - {teachers.set_index('teacher_id').loc[i, 'full_name']}")
    s = c2.selectbox("Subject", subjects["subject_id"].tolist(), format_func=lambda i: f"{i}")
    sec = c3.selectbox("Section", ["A", "B", "C", "D"])
    year = c4.text_input("Academic year", "2024-25")
    if st.button("Assign teacher", type="primary"):
        try:
            with ui.db() as conn:
                ops.assign_teacher(conn, user, t, s, sec, year)
            st.rerun()
        except ops.AdminError as exc:
            st.error(str(exc))
    st.markdown("**Remove assignment**")
    rid = st.selectbox("Assignment", assigns["assignment_id"].tolist(), format_func=lambda i: f"{assigns.set_index('assignment_id').loc[i, 'subject_id']} · sec {assigns.set_index('assignment_id').loc[i, 'section']} · {assigns.set_index('assignment_id').loc[i, 'full_name']}")
    if st.checkbox("Confirm removal") and st.button("Remove"):
        with ui.db() as conn:
            ops.remove_assignment(conn, user, int(rid))
        st.rerun()
with tabs[3]:
    st.write("Enrol every active student of a section in a subject (already-enrolled students are skipped).")
    s = st.selectbox("Subject", subjects["subject_id"].tolist(), key="en_s")
    sec = st.selectbox("Section", ["A", "B", "C", "D"], key="en_sec")
    if st.button("Enrol section"):
        with ui.db() as conn:
            added = ops.enroll_section(conn, user, s, sec)
        st.success(f"{added} new enrolment(s).")
