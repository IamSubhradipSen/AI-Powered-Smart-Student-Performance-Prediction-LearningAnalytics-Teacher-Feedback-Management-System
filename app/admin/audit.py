"""Admin: audit log, agent runs and proposals."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app import auth, ui

user = auth.require_role("admin")
ui.header("Audit log & agents", "Every sensitive action, agent run and decision is recorded here")
tabs = st.tabs(["Audit log", "Agent runs", "Agent proposals"])
with tabs[0]:
    q = st.text_input("Filter by action (e.g. login, marks, backup)", max_chars=40).strip()
    with ui.db() as conn:
        df = pd.read_sql_query("SELECT audit_id, created_at, actor_user_id, action, entity_type, entity_id, details FROM audit_log "
                               "WHERE action LIKE ? ORDER BY audit_id DESC LIMIT 1000", conn, params=[f"%{q}%"])
    ui.show_df(df, height=460)
with tabs[1]:
    with ui.db() as conn:
        runs = pd.read_sql_query("SELECT run_id, agent, actor_user_id, target, status, created_at, tools_json FROM agent_runs ORDER BY run_id DESC LIMIT 300", conn)
    ui.show_df(runs.drop(columns=["tools_json"]), height=300)
    if not runs.empty:
        rid = st.selectbox("Run", runs["run_id"].tolist())
        st.json(__import__("json").loads(runs.set_index("run_id").loc[rid, "tools_json"] or "[]"))
with tabs[2]:
    with ui.db() as conn:
        pr = pd.read_sql_query("SELECT * FROM agent_proposals ORDER BY proposal_id DESC LIMIT 300", conn)
    ui.show_df(pr, height=360)
    st.caption("Agents can only create proposals; teachers or administrators decide. Nothing is changed automatically.")
