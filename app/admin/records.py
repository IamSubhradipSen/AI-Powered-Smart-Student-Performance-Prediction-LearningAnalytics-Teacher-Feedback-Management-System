"""Admin: academic records, feedback records and exports."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app import auth, ui
from src.services import academics
from src.services import feedback as fbs

user = auth.require_role("admin")
ui.header("Academic & feedback records", "Browse, filter and export records. Feedback is never deleted - it can only be hidden from students.")
tabs = st.tabs(["Subject results", "Semester results", "Feedback records"])
with ui.db() as conn:
    res = academics.cohort_subject_results(conn, user)
    sem = academics.cohort_semester_results(conn, user)
    fb = fbs.all_feedback(conn, user)
with tabs[0]:
    c1, c2, c3 = st.columns(3)
    s = c1.selectbox("Semester", ["All"] + sorted(res["semester_id"].unique().tolist()))
    sec = c2.selectbox("Section", ["All"] + sorted(res["section"].unique().tolist()))
    q = c3.text_input("Student name / ID", max_chars=40).strip().lower()
    v = res
    if s != "All":
        v = v[v["semester_id"] == s]
    if sec != "All":
        v = v[v["section"] == sec]
    if q:
        v = v[v["full_name"].str.lower().str.contains(q, regex=False) | v["student_id"].str.lower().str.contains(q, regex=False)]
    st.caption(f"{len(v)} rows")
    ui.show_df(v, height=380)
    ui.downloads("subject_results", {"Subject results": v}, "# Subject results", user, key="rec_res")
with tabs[1]:
    ui.show_df(sem, height=380)
    ui.downloads("semester_results", {"Semester results": sem}, "# Semester results", user, key="rec_sem")
with tabs[2]:
    f = st.selectbox("Status", ["all", "visible", "hidden"])
    v = fb if f == "all" else fb[fb["status"] == f]
    ui.show_df(v.drop(columns=[]), height=320)
    ui.downloads("feedback_records", {"Feedback": v}, "# Feedback records", user, key="rec_fb")
    if not fb.empty:
        fid = st.selectbox("Feedback entry", fb["feedback_id"].tolist())
        cur = fb.set_index("feedback_id").loc[fid, "status"]
        if cur == "visible" and st.button("Hide from student views"):
            with ui.db() as conn:
                fbs.set_feedback_visibility(conn, user, int(fid), False)
            st.rerun()
        if cur == "hidden" and st.button("Make visible again"):
            with ui.db() as conn:
                fbs.set_feedback_visibility(conn, user, int(fid), True)
            st.rerun()
