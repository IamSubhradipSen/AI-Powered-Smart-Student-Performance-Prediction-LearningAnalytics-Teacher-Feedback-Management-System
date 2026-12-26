"""Student: attendance by subject, total, trend and warnings."""
from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from app import auth, ui
from src.analytics import charts
from src.services import academics
from src.services import settings as cfg

user = auth.require_role("student")
sid = user.student_id
dark = ui.dark_mode()
ui.header("Attendance", "Subject-wise attendance, trends and warnings")

with ui.db() as conn:
    att_all = academics.attendance(conn, user, sid)
    by_sem = academics.attendance_overall_by_semester(conn, user, sid)
    warn, crit = cfg.attendance_thresholds(conn)
    if att_all.empty:
        ui.empty_state("No attendance recorded yet.")
        st.stop()
    sem = ui.semester_picker(sorted(att_all["semester_id"].unique().tolist()), key="att_sem")
    att = att_all[att_all["semester_id"] == sem]
    trend = academics.attendance_trend(conn, user, sid, int(sem))

total = att["classes_attended"].sum() / att["classes_held"].sum() * 100
ui.metric_row([("Total attendance", f"{total:.1f}%", f"semester {sem}", "good" if total >= warn else "bad"),
               ("Classes attended", int(att["classes_attended"].sum()), f"of {int(att['classes_held'].sum())} held"),
               ("Subjects below warning", int((att["attendance_pct"] < warn).sum()), f"under {warn:.0f}%", "bad" if (att["attendance_pct"] < warn).any() else "good")])
st.write("")
for r in att.itertuples():
    if r.attendance_pct < crit:
        st.error(f"🚨 {r.subject_name}: {r.attendance_pct:.0f}% - critically low (below {crit:.0f}%). Please speak to your teacher.")
    elif r.attendance_pct < warn:
        st.warning(f"⚠️ {r.subject_name}: {r.attendance_pct:.0f}% - below the {warn:.0f}% warning level.")
fig = go.Figure(go.Bar(x=att["subject_name"], y=att["attendance_pct"], marker_color=["#E4572E" if v < crit else "#F4B942" if v < warn else "#3BB273" for v in att["attendance_pct"]],
                       text=att["attendance_pct"], textposition="outside"))
fig.add_hline(y=warn, line_dash="dash", line_color="#E4572E", annotation_text=f"{warn:.0f}%")
fig.update_layout(yaxis_range=[0, 110], yaxis_title="Attendance %")
c1, c2 = st.columns(2)
with c1:
    ui.show_fig(charts.style(fig, dark, 340, "Subject-wise attendance"), key="att_bar")
with c2:
    ui.show_fig(charts.attendance_trend(trend, dark), key="att_trend")
st.markdown("#### Details")
ui.show_df(att[["subject_code", "subject_name", "classes_held", "classes_attended", "attendance_pct"]].rename(columns={
    "subject_code": "Code", "subject_name": "Subject", "classes_held": "Held", "classes_attended": "Attended", "attendance_pct": "Attendance %"}))
import plotly.express as px
f2 = px.line(by_sem, x="semester_id", y="attendance_pct", markers=True)
f2.update_layout(xaxis_title="Semester", yaxis_title="Attendance %", yaxis_range=[0, 105], xaxis=dict(dtick=1))
ui.show_fig(charts.style(f2, dark, 300, "Attendance by semester"), key="att_sem_line")
