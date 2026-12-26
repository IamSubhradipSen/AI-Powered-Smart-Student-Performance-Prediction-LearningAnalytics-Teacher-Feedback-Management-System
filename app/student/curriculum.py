"""Student: curriculum structure, credit limits per category and credits completed."""
from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from app import auth, ui
from src.analytics import charts
from src.services import curriculum

user = auth.require_role("student")
dark = ui.dark_mode()
ui.header("Curriculum & credits", "B.Tech Data Science - credit requirements per category and your progress")
with ui.db() as conn:
    prog = curriculum.student_credit_progress(conn, user, user.student_id)
    plan = curriculum.semester_plan(conn)
graded = prog[prog["graded"] == 1]
req, earned = float(graded["required"].sum()), float(graded["earned"].sum())
ui.metric_row([("Graded credits earned", f"{earned:g}", f"of {req:g} required"), ("Remaining graded credits", f"{max(req - earned, 0):g}", ""),
               ("Total programme credits", f"{float(prog['required'].sum()):g}", "includes 11 non-graded")])
st.write("")
fig = go.Figure()
fig.add_bar(y=graded["category"], x=graded["earned"], name="Earned", orientation="h", marker_color="#3BB273")
fig.add_bar(y=graded["category"], x=graded["remaining"], name="Remaining", orientation="h", marker_color="#CBD5E1")
fig.update_layout(barmode="stack", xaxis_title="Credits", yaxis_title="")
ui.show_fig(charts.style(fig, dark, 330, "Credits by category (minimum required = maximum allowed)"), key="cur_prog")
ui.show_df(prog.rename(columns={"category": "Category", "description": "Description", "required": "Min required", "maximum": "Max credits", "attempted": "Registered",
                                "earned": "Earned", "remaining": "Remaining"}).drop(columns=["graded"]))
ui.disclaimer("Non-graded requirements (NGCR) and the bridge course are credit requirements only; they carry no marks and are not part of SGPA/CGPA.")
st.markdown("#### Semester plan")
ui.show_df(plan)
