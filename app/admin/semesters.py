"""Admin: semesters, configurable grade scale and academic rules."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app import auth, ui
from src.services import academics, admin_ops as ops
from src.services import settings as cfg

user = auth.require_role("admin")
ui.header("Semesters & rules", "Semesters, grade thresholds, risk definitions and attendance rules - all configurable")
tabs = st.tabs(["Semesters", "Grade scale", "Rules & thresholds"])
with tabs[0]:
    with ui.db() as conn:
        sems = academics.semesters(conn)
    ui.show_df(sems.rename(columns={"semester_id": "ID", "semester_name": "Name"}))
    c1, c2 = st.columns(2)
    new = c1.text_input("New semester name", max_chars=40)
    if c1.button("Add semester") and new:
        try:
            with ui.db() as conn:
                ops.create_semester(conn, user, new)
            st.rerun()
        except ops.AdminError as exc:
            st.error(str(exc))
    sid = c2.selectbox("Rename semester", sems["semester_id"].tolist())
    nm = c2.text_input("New name", max_chars=40, key="rn")
    if c2.button("Rename") and nm:
        try:
            with ui.db() as conn:
                ops.rename_semester(conn, user, int(sid), nm)
            st.rerun()
        except ops.AdminError as exc:
            st.error(str(exc))
with tabs[1]:
    st.write("Marks-to-grade rules. The lowest grade must start at 0. These thresholds are illustrative and editable - they are not an institutional standard.")
    with ui.db() as conn:
        scale = pd.DataFrame([vars(g) for g in cfg.load_grade_scale(conn)])
    edited = st.data_editor(scale.rename(columns={"grade": "Grade", "min_marks": "Min marks", "grade_point": "Grade point", "is_pass": "Pass?"}), num_rows="dynamic",
                            hide_index=True, width="stretch", key="grade_editor")
    if st.button("Save grade scale", type="primary"):
        rows = [(str(r["Grade"]).strip(), float(r["Min marks"]), float(r["Grade point"]), int(bool(r["Pass?"]))) for _, r in edited.dropna(subset=["Grade"]).iterrows()]
        try:
            with ui.db() as conn:
                cfg.save_grade_scale(conn, rows, user.user_id)
            st.success("Grade scale saved. New marks entries use it; existing grades are unchanged until marks are saved again.")
        except ValueError as exc:
            st.error(str(exc))
with tabs[2]:
    with ui.db() as conn:
        settings = cfg.all_settings(conn)
    for key, value, desc in settings:
        c1, c2 = st.columns([3, 1])
        new_val = c2.text_input(key, value, key=f"set_{key}", label_visibility="collapsed")
        c1.markdown(f"**{key}** - {desc}")
        if new_val != value:
            try:
                with ui.db() as conn:
                    ops.update_setting(conn, user, key, new_val)
                st.toast(f"{key} updated")
                st.rerun()
            except ops.AdminError as exc:
                st.error(str(exc))
    st.caption("Risk categories: High if SGPA < high threshold; Moderate if SGPA < moderate threshold; otherwise Low. Retrain the ML models after changing risk thresholds.")
