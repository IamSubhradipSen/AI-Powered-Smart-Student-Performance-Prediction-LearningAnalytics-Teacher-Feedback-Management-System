"""Student: personalised weekly study planner with goal tracking."""
from __future__ import annotations

import streamlit as st

from app import auth, ui
from src import agents
from src.recommendations import study_plan

user = auth.require_role("student")
sid = user.student_id
ui.header("Study planner", "Your weak subjects, priorities and a weekly schedule you can tick off")

with ui.db() as conn:
    weak = study_plan.weak_subjects(conn, user, sid)
    plan, tasks = study_plan.latest_plan(conn, user, sid)
st.markdown("#### Learning priorities")
if weak.empty:
    ui.empty_state("No results yet, so there is nothing to prioritise.")
    st.stop()
ui.show_df(weak.rename(columns={"subject_code": "Code", "subject_name": "Subject", "total_marks": "Total", "grade": "Grade", "internal_pct": "Internal %",
                                "attendance_pct": "Attendance %", "weakness": "Weakness score", "reason": "Why"}).drop(columns=["subject_id", "is_weak"]))
st.caption("Weakness score = 60% marks gap + 25% attendance gap + 15% internal-marks gap (higher = needs more time).")
st.markdown("#### Generate this week's plan")
hours = st.slider("Study hours available per week", 6, 40, 14)
if st.button("Create plan", type="primary"):
    with ui.db() as conn:
        res = agents.run_agent(conn, user, "study_planning", student_id=sid, weekly_hours=float(hours))
        study_plan.save_plan(conn, user, sid, res.extra["tasks"], "Weekly plan")
    ui.toast_ok("Plan saved")
    st.rerun()
if plan is None:
    ui.empty_state("No plan yet - create one above.", "📝")
    st.stop()
done = int(tasks["is_done"].sum())
st.markdown(f"#### Plan for week of {plan['week_start']}")
st.progress(done / len(tasks) if len(tasks) else 0.0, text=f"{done} of {len(tasks)} goals completed")
for day, group in tasks.groupby("day_of_week", sort=True):
    st.markdown(f"**{study_plan.DAYS[int(day)]}**")
    for r in group.itertuples():
        checked = st.checkbox(f"{r.task} - {r.hours:g} h", value=bool(r.is_done), key=f"task_{r.task_id}")
        if checked != bool(r.is_done):
            with ui.db() as conn:
                study_plan.set_task_done(conn, user, int(r.task_id), checked)
            st.rerun()
