"""Admin: curriculum catalogue, category credit limits and plan validation."""
from __future__ import annotations

import plotly.express as px
import streamlit as st

from app import auth, ui
from src.analytics import charts
from src.services import curriculum

user = auth.require_role("admin")
dark = ui.dark_mode()
ui.header("Curriculum structure", "Category credit limits (minimum required / maximum), the 8-semester plan and the course catalogue")
with ui.db() as conn:
    cats = curriculum.category_summary(conn)
    problems = curriculum.validate_plan(conn)
    plan = curriculum.semester_plan(conn)
    cat = curriculum.catalogue(conn)
if problems:
    for p in problems:
        st.error(p)
else:
    st.success("The semester plan satisfies every category's minimum and maximum credit limit.")
ui.show_df(cats.rename(columns={"category": "Category", "description": "Description", "required": "Min required", "maximum": "Max credits", "planned": "In plan",
                                "catalogue": "In catalogue", "status": "Status"}).drop(columns=["graded"]))
c1, c2 = st.columns(2)
with c1:
    fig = px.bar(plan, x="semester", y="credits", text="credits", color_discrete_sequence=["#6366F1"])
    fig.update_layout(xaxis=dict(dtick=1), yaxis_title="Credits")
    ui.show_fig(charts.style(fig, dark, 320, "Credit load per semester"), key="cur_load")
with c2:
    ui.show_df(plan, height=320)
st.markdown("#### Course catalogue")
f1, f2, f3 = st.columns(3)
cat_f = f1.selectbox("Category", ["All"] + sorted(cat["category"].unique().tolist()))
st_f = f2.selectbox("Status", ["All", "planned", "elective_pool", "non_graded"])
q = f3.text_input("Search code or title", max_chars=40).strip().lower()
v = cat
if cat_f != "All":
    v = v[v["category"] == cat_f]
if st_f != "All":
    v = v[v["status"] == st_f]
if q:
    v = v[v["course_code"].str.lower().str.contains(q, regex=False) | v["title"].str.lower().str.contains(q, regex=False)]
ui.show_df(v.rename(columns={"course_code": "Code", "title": "Title", "category": "Category", "course_type": "Type", "ltpj": "L-T-P-J", "credits": "Credits",
                             "semester_id": "Semester", "status": "Status"}), height=380)
st.caption("The semester placement and the choice of specialization/open electives are demo assumptions (the curriculum report gives course lists and credit limits only).")
