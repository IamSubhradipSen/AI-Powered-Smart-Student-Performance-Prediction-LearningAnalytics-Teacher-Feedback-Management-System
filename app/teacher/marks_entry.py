"""Teacher: enter/modify marks and attendance for assigned subjects with validation and automatic recalculation."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app import auth, ui
from src.authentication.access import AccessDeniedError
from src.services import academics, admin_ops, marks

user = auth.require_role("teacher")
ui.header("Marks & attendance entry", "Totals, grades, SGPA and CGPA are recalculated automatically when you save")
with ui.db() as conn:
    assigned = academics.teacher_subject_list(conn, user)
    templates = pd.read_sql_query("SELECT template_id, name, description FROM assessment_templates ORDER BY template_id", conn)
if assigned.empty:
    ui.empty_state("You have no teaching assignments.")
    st.stop()
labels = {f"{r.subject_id}|{r.section}": f"Sem {r.semester_id} · {r.subject_code} {r.subject_name} · Section {r.section}" for r in assigned.itertuples()}
choice = st.selectbox("Subject and section", list(labels), format_func=lambda k: labels[k])
subject_id, section = choice.split("|")
row = assigned[(assigned["subject_id"] == subject_id) & (assigned["section"] == section)].iloc[0]
st.caption(f"Assessment template: **{row['template_id'] or 'custom'}** - internal tests 15 + 15 marks, other components total 30, final exam entered out of 100 (scaled to 40).")
with st.expander("Change assessment template for this subject"):
    new_t = st.selectbox("Template", templates["template_id"].tolist(), index=templates["template_id"].tolist().index(row["template_id"]) if row["template_id"] in templates["template_id"].tolist() else 0,
                         format_func=lambda t: f"{t} - {templates.set_index('template_id').loc[t, 'description']}")
    if st.button("Apply template"):
        try:
            with ui.db() as conn:
                admin_ops.change_subject_template(conn, user, subject_id, new_t)
            ui.toast_ok("Template updated")
            st.rerun()
        except (admin_ops.AdminError, AccessDeniedError) as exc:
            st.error(str(exc))

tab1, tab2 = st.tabs(["Marks", "Attendance"])
with tab1:
    with ui.db() as conn:
        grid = marks.marks_grid(conn, user, subject_id, section)
        comps = marks.components_for_subject(conn, subject_id)
    cfgs = {c.component_name: st.column_config.NumberColumn(f"{c.component_name} (/{c.max_marks:g})", min_value=0.0, max_value=float(c.max_marks), step=0.5) for c in comps.itertuples()}
    cfgs["Final exam (/100)"] = st.column_config.NumberColumn("Final exam (/100)", min_value=0.0, max_value=100.0, step=0.5)
    edited = st.data_editor(grid, hide_index=True, width="stretch", key=f"marks_{subject_id}_{section}", disabled=["student_id", "roll_number", "full_name"],
                            column_config={"student_id": "ID", "roll_number": "Reg. no.", "full_name": "Name", **cfgs}, height=420)
    if st.button("Save marks", type="primary"):
        try:
            with ui.db() as conn:
                n = marks.save_marks(conn, user, subject_id, section, edited.to_dict("records"))
            ui.toast_ok(f"Saved marks for {n} students")
        except marks.ValidationFailed as exc:
            st.error("Nothing was saved. Please fix:")
            for e in exc.errors[:15]:
                st.write("• " + e)
        except AccessDeniedError as exc:
            st.error(str(exc))
with tab2:
    with ui.db() as conn:
        agrid = marks.attendance_grid(conn, user, subject_id, section)
    aed = st.data_editor(agrid, hide_index=True, width="stretch", key=f"att_{subject_id}_{section}", disabled=["student_id", "roll_number", "full_name"],
                         column_config={"student_id": "ID", "roll_number": "Reg. no.", "full_name": "Name",
                                        "classes_held": st.column_config.NumberColumn("Classes held", min_value=1, step=1),
                                        "classes_attended": st.column_config.NumberColumn("Classes attended", min_value=0, step=1)}, height=420)
    if st.button("Save attendance", type="primary"):
        try:
            with ui.db() as conn:
                n = marks.save_attendance(conn, user, subject_id, section, aed.to_dict("records"))
            ui.toast_ok(f"Saved attendance for {n} students")
        except marks.ValidationFailed as exc:
            st.error("Nothing was saved. Please fix:")
            for e in exc.errors[:15]:
                st.write("• " + e)
        except AccessDeniedError as exc:
            st.error(str(exc))
