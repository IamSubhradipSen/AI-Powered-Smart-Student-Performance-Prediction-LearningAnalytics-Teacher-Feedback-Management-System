"""Teacher overview."""
from __future__ import annotations

import streamlit as st

from app import auth, components, ui
from src.analytics import charts
from src.ml import predict
from src.services import academics
from src.services import settings as cfg

user = auth.require_role("teacher")
dark = ui.dark_mode()
ui.ensure_ml()
with ui.db() as conn:
    assigned = academics.teacher_subject_list(conn, user)
    students = academics.cohort_students(conn, user)
    res_all = academics.cohort_subject_results(conn, user)
    outlook = predict.cohort_outlook(conn, user)
    warn = cfg.attendance_thresholds(conn)[0]
    me = conn.execute("SELECT full_name, department FROM teachers WHERE teacher_id=?", (user.teacher_id,)).fetchone()
ui.header(f"Welcome, {me['full_name']}", f"{me['department']} · {assigned['subject_id'].nunique()} subjects · sections {', '.join(sorted(assigned['section'].unique()))}")
if res_all.empty:
    ui.empty_state("No student data in your sections yet.")
    st.stop()
latest = int(res_all["semester_id"].max())
cur = res_all[res_all["semester_id"] == latest]
need = outlook[outlook["risk_label"] == "High"]
ui.metric_row([("Students", len(students), "in your sections"), ("Class average", f"{cur['total_marks'].mean():.1f}", f"semester {latest}"),
               ("Low attendance", int((cur.groupby('student_id')['attendance_pct'].mean() < warn).sum()), f"avg below {warn:.0f}%", "warn"),
               ("May need support", len(need), "estimated high risk", "bad" if len(need) else "good")])
st.write("")
c1, c2 = st.columns(2)
with c1:
    ui.show_fig(charts.subject_comparison(cur, dark), key="t_subj")
with c2:
    ui.show_fig(charts.risk_distribution(outlook["risk_label"].value_counts().to_dict(), dark), key="t_risk")
st.markdown("#### Students who may benefit from academic support")
ui.disclaimer("Estimates from synthetic demo data to help prioritise conversations - not decisions about students.")
ui.show_df(need[["student_id", "full_name", "section", "latest_sgpa", "predicted_next_sgpa", "p_high", "att_mean"]].rename(columns={
    "student_id": "ID", "full_name": "Name", "section": "Section", "latest_sgpa": "Latest SGPA", "predicted_next_sgpa": "Est. next SGPA",
    "p_high": "P(high risk)", "att_mean": "Avg attendance %"}).round(2))
st.markdown("#### My teaching assignments")
ui.show_df(assigned.rename(columns={"subject_code": "Code", "subject_name": "Subject", "semester_id": "Semester", "section": "Section", "template_id": "Template",
                                    "academic_year": "Academic year"}).drop(columns=["subject_id"]))
