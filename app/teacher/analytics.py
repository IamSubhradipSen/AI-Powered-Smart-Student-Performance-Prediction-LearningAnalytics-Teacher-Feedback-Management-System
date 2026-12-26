"""Teacher: interactive class analytics (descriptive, diagnostic, predictive, prescriptive, learning)."""
from __future__ import annotations

import streamlit as st

from app import auth, components, ui
from src.analytics import charts
from src.ml import predict
from src.services import academics
from src.services import settings as cfg

user = auth.require_role("teacher")
dark = ui.dark_mode()
ui.header("Class analytics", "Interactive dashboards for the students in your sections")
c1, c2, c3 = st.columns(3)
section = c1.selectbox("Section", components.section_options(user))
with ui.db() as conn:
    sem_all = academics.cohort_semester_results(conn, user, section)
    if sem_all.empty:
        ui.empty_state("No data in scope.")
        st.stop()
    sems = sorted(sem_all["semester_id"].unique().tolist())
    sem = c2.selectbox("Semester", sems, index=len(sems) - 1, format_func=lambda s: f"Semester {s}")
    res_all = academics.cohort_subject_results(conn, user, section)
    res = res_all[res_all["semester_id"] == sem]
    subj_opts = ["All subjects"] + sorted(res["subject_name"].unique().tolist())
    subj = c3.selectbox("Subject", subj_opts)
    comps = academics.cohort_component_scores(conn, user, section, sem)
    warn = cfg.attendance_thresholds(conn)[0]
view = res if subj == "All subjects" else res[res["subject_name"] == subj]
ui.metric_row([("Students", view["student_id"].nunique(), ""), ("Average marks", f"{view['total_marks'].mean():.1f}", ""),
               ("Highest / lowest", f"{view['total_marks'].max():.0f} / {view['total_marks'].min():.0f}", ""),
               ("Average attendance", f"{view['attendance_pct'].mean():.1f}%", "")])
st.write("")
tabs = st.tabs(["Descriptive", "Attendance", "Assessments", "Subjects & semesters", "Diagnostic", "Predictive & learning", "Prescriptive"])
with tabs[0]:
    a, b = st.columns(2)
    with a:
        ui.show_fig(charts.marks_distribution(view, dark=dark), key="an_marks")
    with b:
        ui.show_fig(charts.grade_distribution(view, dark), key="an_grade")
    ui.show_fig(charts.class_heatmap(res if subj == "All subjects" else view.assign(), dark), key="an_heat")
with tabs[1]:
    ui.show_fig(charts.attendance_distribution(view, warn, dark), key="an_att")
    low = view.groupby(["student_id", "full_name"])["attendance_pct"].mean().round(1).reset_index().sort_values("attendance_pct").head(15)
    st.markdown("**Lowest average attendance**")
    ui.show_df(low.rename(columns={"attendance_pct": "Avg attendance %"}))
with tabs[2]:
    ui.show_fig(charts.internal_assessment_comparison(comps if subj == "All subjects" else comps[comps["subject_code"].isin(view["subject_code"])], dark), key="an_int")
with tabs[3]:
    a, b = st.columns(2)
    with a:
        ui.show_fig(charts.subject_comparison(res, dark), key="an_subj")
    with b:
        ui.show_fig(charts.semester_comparison(sem_all, dark), key="an_sem")
    ui.show_fig(charts.subject_semester_heatmap(res_all, dark), key="an_hm2")
with tabs[4]:
    fig, r = charts.attendance_vs_marks(view, dark)
    ui.show_fig(fig, key="an_scatter")
    for n in charts.diagnostic_notes(view):
        st.write("• " + n)
with tabs[5]:
    ui.ensure_ml()
    with ui.db() as conn:
        out = predict.cohort_outlook(conn, user, section)
        clusters, centers = predict.cluster_assignments(conn, user, section)
    a, b = st.columns(2)
    with a:
        ui.show_fig(charts.risk_distribution(out["risk_label"].value_counts().to_dict(), dark), key="an_risk")
    with b:
        ui.show_fig(charts.cluster_scatter(clusters, dark), key="an_clu")
    st.markdown("**Learner groups (K-Means)**")
    ui.show_df(centers[["name", "students", "cgpa", "att_mean", "internal_pct", "sgpa_slope"]].round(2).rename(columns={"name": "Group", "students": "Students (all sections)", "cgpa": "CGPA",
                                                                                                                    "att_mean": "Attendance %", "internal_pct": "Internal %", "sgpa_slope": "SGPA trend"}))
    ui.disclaimer("Predictions and groups come from synthetic demo data and are estimates, not guarantees.")
with tabs[6]:
    st.markdown("**Suggested actions (for you to review)**")
    for a in charts.prescriptive_actions(res, warn):
        st.write("• " + a)
    ui.disclaimer("These are suggestions generated from the numbers; decisions remain with teachers.")
