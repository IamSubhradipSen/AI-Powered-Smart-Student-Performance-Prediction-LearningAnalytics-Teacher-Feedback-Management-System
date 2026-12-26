"""Teacher: risk classification, SHAP explanations, clusters and model transparency."""
from __future__ import annotations

import streamlit as st

from app import auth, components, ui
from src.analytics import charts
from src.ml import models as M
from src.ml import predict
from src.ml.models import LIMITATIONS

user = auth.require_role("teacher")
dark = ui.dark_mode()
ui.header("Risk & predictions", "Estimates to help prioritise support - explained, never final")
ui.ensure_ml()
section = st.selectbox("Section", components.section_options(user))
with ui.db() as conn:
    out = predict.cohort_outlook(conn, user, section)
    mrisk = M.metrics_of(conn, "risk")
if out.empty:
    ui.empty_state("No students in scope.")
    st.stop()
c1, c2 = st.columns([2, 3])
with c1:
    ui.show_fig(charts.risk_distribution(out["risk_label"].value_counts().to_dict(), dark), key="rk_dist")
with c2:
    level = st.multiselect("Show risk levels", ["High", "Moderate", "Low"], default=["High", "Moderate"])
    ui.show_df(out[out["risk_label"].isin(level)][["student_id", "full_name", "section", "latest_sgpa", "predicted_next_sgpa", "risk_label", "p_high", "att_mean", "fail_cum"]].rename(columns={
        "student_id": "ID", "full_name": "Name", "section": "Sec", "latest_sgpa": "Latest SGPA", "predicted_next_sgpa": "Est. next SGPA", "risk_label": "Risk",
        "p_high": "P(high)", "att_mean": "Attendance %", "fail_cum": "Failed subjects"}).round(2), height=320)
if st.button("Save these predictions to history"):
    with ui.db() as conn:
        predict.cohort_outlook(conn, user, section, save=True)
    ui.toast_ok("Predictions saved")
st.markdown("### Explain one student's estimate")
pick = st.selectbox("Student", out["student_id"].tolist(), format_func=lambda i: f"{i} - {out.set_index('student_id').loc[i, 'full_name']}")
with ui.db() as conn:
    one = predict.next_semester_outlook(conn, user, pick, save=True, explain=True)
components.prediction_block(one, dark, "rk")
with st.expander("About these models and their limits"):
    if mrisk:
        m = mrisk["metrics"][mrisk["algorithm"]]
        st.write(f"Risk model: **{mrisk['algorithm']}** (version {mrisk['version']}). Held-out accuracy {m['accuracy']:.2f}, macro F1 {m['f1_macro']:.2f}.")
    st.write(LIMITATIONS)
    st.write("Risk levels are defined by next-semester SGPA thresholds (configurable by the administrator). Predictions must not be used for automatic decisions, labels or penalties.")
