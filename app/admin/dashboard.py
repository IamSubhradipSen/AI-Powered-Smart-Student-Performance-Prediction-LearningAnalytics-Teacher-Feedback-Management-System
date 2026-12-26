"""Admin: system overview."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app import auth, ui
from src.analytics import charts
from src.ml import models as M
from src.ml import predict
from src.services import academics

user = auth.require_role("admin")
dark = ui.dark_mode()
ui.header("Administration overview", "System statistics, academic health and model status")
ui.ensure_ml()
with ui.db() as conn:
    n = {k: conn.execute(q).fetchone()[0] for k, q in {
        "Students": "SELECT COUNT(*) FROM students WHERE is_active=1", "Teachers": "SELECT COUNT(*) FROM teachers WHERE is_active=1",
        "Subjects": "SELECT COUNT(*) FROM subjects", "Feedback entries": "SELECT COUNT(*) FROM teacher_feedback",
        "Pending agent proposals": "SELECT COUNT(*) FROM agent_proposals WHERE status='pending'", "Active accounts": "SELECT COUNT(*) FROM users WHERE is_active=1"}.items()}
    sem = academics.cohort_semester_results(conn, user)
    res = academics.cohort_subject_results(conn, user)
    outlook = predict.cohort_outlook(conn, user)
    models = M.list_models(conn)
    audit = pd.read_sql_query("SELECT created_at, actor_user_id, action, entity_type, entity_id FROM audit_log ORDER BY audit_id DESC LIMIT 12", conn)
ui.metric_row([(k, v, "") for k, v in list(n.items())[:3]])
st.write("")
ui.metric_row([(k, v, "") for k, v in list(n.items())[3:]])
st.write("")
a, b = st.columns(2)
with a:
    ui.show_fig(charts.semester_comparison(sem, dark), key="ad_sem")
with b:
    ui.show_fig(charts.risk_distribution(outlook["risk_label"].value_counts().to_dict(), dark), key="ad_risk")
a, b = st.columns(2)
with a:
    ui.show_fig(charts.grade_distribution(res, dark), key="ad_grade")
with b:
    st.markdown("#### Active ML models")
    active = models[models["is_active"] == 1][["task", "algorithm", "version", "n_train"]]
    ui.show_df(active)
st.markdown("#### Recent activity")
ui.show_df(audit, height=300)
