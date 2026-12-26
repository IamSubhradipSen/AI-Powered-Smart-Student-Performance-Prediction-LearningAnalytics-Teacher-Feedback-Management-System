"""Student: progress, ML predictions with plain-language explanations (SHAP) and a what-if simulator."""
from __future__ import annotations

import streamlit as st

from app import auth, ui
from src.analytics import charts
from src.ml import explain, predict
from src.services import academics

user = auth.require_role("student")
sid = user.student_id
dark = ui.dark_mode()
ui.header("Progress & predictions", "Estimates about your next results - to guide your effort, never a verdict")
ui.ensure_ml()

with ui.db() as conn:
    sems = academics.semester_results(conn, user, sid)
    out = predict.next_semester_outlook(conn, user, sid, save=True, explain=True)
    cluster = predict.student_cluster(conn, user, sid)
    latest = int(sems["semester_id"].max())
    marks = predict.subject_marks_prediction(conn, user, sid, latest, save=True)
    subs = academics.subject_results(conn, user, sid, latest)

tab1, tab2, tab3 = st.tabs(["Next semester", "Before-the-exam marks", "What-if explorer"])
with tab1:
    if not out["available"]:
        ui.empty_state(out["reason"])
    else:
        ui.metric_row([("Estimated next SGPA", f"{out['predicted_next_sgpa']:.2f}", f"latest {out['latest_sgpa']:.2f}"),
                       ("Risk indication", out["risk_label"], "estimate", ui.RISK_TONE[out["risk_label"]]),
                       ("Learner group", cluster["name"].split(" (")[0] if cluster else "n/a", "K-Means pattern group")])
        st.write("")
        c1, c2 = st.columns(2)
        probs = out["probabilities"]
        c1.plotly_chart(charts.risk_distribution({k: round(v * 100, 1) for k, v in probs.items()}, dark).update_layout(title="Chance of each risk level (%)"), width="stretch")
        with c2:
            ui.show_fig(charts.contributions_chart(out["explanation_sgpa"]["contributions"], dark, "What shaped your SGPA estimate"), key="p_sgpa_contrib")
        st.markdown("**In plain language**")
        for line in explain.plain_language(out["explanation_sgpa"]):
            st.write("• " + line)
        st.caption(f"Explanation method: {out['explanation_sgpa']['method']}.")
        ui.disclaimer(out["disclaimer"])
with tab2:
    st.write(f"Semester {latest}: the model estimates your final total from your **internal marks and attendance**, before the final exam.")
    ui.show_df(marks.rename(columns={"subject_code": "Code", "subject_name": "Subject", "internal_total": "Internal (/60)", "attendance_pct": "Attendance %",
                                      "predicted_total": "Estimated total", "predicted_grade": "Estimated grade", "total_marks": "Recorded total",
                                      "difference": "Recorded - estimate"}).drop(columns=["subject_id"]))
    ui.disclaimer("Differences are normal: the final exam is the biggest unknown.")
with tab3:
    st.write("Try different internal marks or attendance to see how the estimate moves. This is only for exploring - it changes nothing.")
    choice = st.selectbox("Subject", subs["subject_id"].tolist(), format_func=lambda k: subs.set_index("subject_id").loc[k, "subject_name"])
    row = subs.set_index("subject_id").loc[choice]
    internal = st.slider("Internal marks (out of 60)", 0.0, 60.0, float(row["internal_total"]), 0.5)
    with ui.db() as conn:
        att = academics.attendance(conn, user, sid, latest).set_index("subject_id").loc[choice, "attendance_pct"]
    attendance = st.slider("Attendance %", 0.0, 100.0, float(att), 1.0)
    with ui.db() as conn:
        res = predict.what_if_marks(conn, user, sid, choice, internal, attendance)
    ui.metric_row([("Estimated total", f"{res['predicted_total']:.1f}", "out of 100"), ("Estimated grade", res["predicted_grade"], "based on the grade scale")])
    ui.disclaimer(res["disclaimer"])
