"""Admin: ML model registry, evaluation, explainability and retraining."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from app import auth, ui
from src.analytics import charts
from src.ml import models as M
from src.ml import predict

user = auth.require_role("admin")
dark = ui.dark_mode()
ui.header("ML models", "Versions, evaluation metrics, feature importance and retraining")
ui.ensure_ml()
st.warning(M.LIMITATIONS)
with ui.db() as conn:
    reg = M.list_models(conn)
tabs = st.tabs(["Active models & metrics", "Explainability", "Versions & retraining"])
with tabs[0]:
    for task, title in M.TASKS.items():
        with ui.db() as conn:
            info = M.metrics_of(conn, task)
        st.markdown(f"#### {title}")
        if not info:
            ui.empty_state("Not trained yet.")
            continue
        st.caption(f"Algorithm: **{info['algorithm']}** · version {info['version']} · split: {info['params'].get('split', 'n/a')} · CV: {info['params'].get('cv', 'n/a')}")
        if task == "clusters":
            st.write(f"Silhouette score: **{info['metrics']['silhouette']:.3f}** (by k: " + ", ".join(f"k={k}: {v:.3f}" for k, v in info["metrics"]["silhouette_by_k"].items()) + ")")
            continue
        rows = []
        for algo, m in info["metrics"].items():
            row = {"Algorithm": algo + ("  ← selected" if algo == info["algorithm"] else "")}
            row.update({k: round(v, 3) for k, v in m.items() if isinstance(v, (int, float))})
            rows.append(row)
        ui.show_df(pd.DataFrame(rows))
        if task == "risk":
            cm = info["metrics"][info["algorithm"]]
            ui.show_fig(charts.confusion_matrix_fig(cm["confusion_matrix"], cm["labels"], dark), key="cm")
with tabs[1]:
    task = st.selectbox("Model", ["marks", "next_sgpa", "risk"], format_func=lambda t: M.TASKS[t])
    with ui.db() as conn:
        imp, method = predict.model_feature_importance(conn, task)
    ui.show_fig(charts.feature_importance(imp, dark, title=f"Feature importance ({method})"), key="imp")
with tabs[2]:
    show = reg.drop(columns=["metrics_json"])
    ui.show_df(show, height=260)
    if not reg.empty:
        mid = st.selectbox("Activate version", reg["model_id"].tolist(), format_func=lambda i: f"#{i} · {reg.set_index('model_id').loc[i, 'task']} · {reg.set_index('model_id').loc[i, 'version']}")
        if st.button("Make this version active"):
            with ui.db() as conn:
                M.activate_model(conn, int(mid), user.user_id)
            st.rerun()
    st.markdown("**Retrain all models**")
    full = st.checkbox("Full training (slower, larger forests)", value=False)
    if st.button("Retrain now", type="primary"):
        with st.spinner("Training... this can take a minute."):
            with ui.db() as conn:
                summary = M.train_all(conn, created_by=user.user_id, quick=not full)
        st.success("New versions trained and activated: " + ", ".join(f"{k} → {v['algorithm']}" for k, v in summary.items()))
        st.rerun()
    st.caption("Retraining creates new versions; older versions stay in the registry so you can switch back.")
