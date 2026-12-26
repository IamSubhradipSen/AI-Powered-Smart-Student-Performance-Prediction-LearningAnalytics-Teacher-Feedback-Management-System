"""Teacher: search authorised students and open their full academic view."""
from __future__ import annotations

import streamlit as st

from app import auth, components, ui
from src.services import academics

user = auth.require_role("teacher")
ui.header("Student search", "Find students in your sections by ID, name, registration number or section")
with ui.db() as conn:
    students = academics.cohort_students(conn, user)
if students.empty:
    ui.empty_state("No students are assigned to you.")
    st.stop()
c1, c2 = st.columns([3, 1])
query = c1.text_input("Search (ID, name or registration number)", placeholder="e.g. STU0012, Priya, 24BDS1012", max_chars=60).strip().lower()
section = c2.selectbox("Section", components.section_options(user))
found = students
if section != "All":
    found = found[found["section"] == section]
if query:
    mask = (found["student_id"].str.lower().str.contains(query, regex=False) | found["full_name"].str.lower().str.contains(query, regex=False)
            | found["roll_number"].str.lower().str.contains(query, regex=False))
    found = found[mask]
st.caption(f"{len(found)} student(s) found")
ui.show_df(found[["student_id", "roll_number", "full_name", "section", "branch"]].rename(columns={"student_id": "ID", "roll_number": "Reg. no.",
                                                                                                  "full_name": "Name", "section": "Section", "branch": "Branch"}), height=260)
if found.empty:
    st.stop()
pick = st.selectbox("Open student", found["student_id"].tolist(), format_func=lambda i: f"{i} - {found.set_index('student_id').loc[i, 'full_name']}")
components.student_detail(user, pick, key="ts")
