"""Admin: assessment templates (A/B/C) and subject template overview."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app import auth, ui
from src.services import admin_ops as ops

user = auth.require_role("admin")
ui.header("Assessment templates", "Internal total = 60: Internal Test 1 (15) + Internal Test 2 (15) + a 30-mark template")
with ui.db() as conn:
    tmpl = pd.read_sql_query("SELECT t.template_id, t.description, c.component_name, c.max_marks, c.display_order FROM assessment_templates t "
                             "JOIN assessment_template_components c USING(template_id) ORDER BY t.template_id, c.display_order", conn)
    subj = pd.read_sql_query("SELECT subject_id, subject_code, subject_name, semester_id, template_id FROM subjects ORDER BY semester_id, subject_code", conn)
tabs = st.tabs(["Templates", "Subjects using templates"])
with tabs[0]:
    for tid, g in tmpl.groupby("template_id"):
        st.markdown(f"#### Template {tid}: {g['description'].iloc[0]}")
        cols = st.columns(len(g))
        vals = {}
        for col, r in zip(cols, g.itertuples()):
            vals[r.component_name] = col.number_input(r.component_name, 1.0, 30.0, float(r.max_marks), 0.5, key=f"t_{tid}_{r.component_name}")
        st.caption(f"Template total: {sum(vals.values()):g} / 30 (must equal 30)")
        if st.button(f"Save template {tid}", key=f"save_{tid}"):
            try:
                with ui.db() as conn:
                    ops.update_template_marks(conn, user, tid, vals)
                st.success("Saved. Applies to subjects created or switched to this template afterwards.")
            except ops.AdminError as exc:
                st.error(str(exc))
with tabs[1]:
    ui.show_df(subj, height=420)
    s = st.selectbox("Subject", subj["subject_id"].tolist())
    t = st.selectbox("Switch to template", ["A", "B", "C"])
    if st.button("Switch template"):
        try:
            with ui.db() as conn:
                ops.change_subject_template(conn, user, s, t)
            st.success("Template changed.")
        except ops.AdminError as exc:
            st.error(str(exc))
    st.caption("A switch is blocked once quiz/assignment marks exist for the subject, to protect recorded marks.")
