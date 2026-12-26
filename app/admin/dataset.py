"""Admin: synthetic dataset management, backups and restore."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app import auth, ui
from src.database import backup as bk
from src.reports import export as E

user = auth.require_role("admin")
ui.header("Datasets & backups", "Inspect and export the synthetic demo data, create backups and restore them")
st.info("All data in this application is SYNTHETIC demonstration data. Do not load real student records without proper consent and security review.")
tabs = st.tabs(["Dataset overview", "Export", "Backups & restore"])
TABLES = ["students", "teachers", "subjects", "enrollments", "subject_results", "semester_results", "attendance", "attendance_log", "assessment_components",
          "assessment_scores", "teacher_feedback", "feedback_items", "ml_predictions", "study_plans", "agent_runs", "audit_log"]
with tabs[0]:
    with ui.db() as conn:
        counts = pd.DataFrame([(t, conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in TABLES], columns=["Table", "Rows"])
    ui.show_df(counts)
with tabs[1]:
    t = st.selectbox("Table", TABLES)
    with ui.db() as conn:
        df = pd.read_sql_query(f"SELECT * FROM {t} LIMIT 20000", conn)  # table name comes from the fixed list above
    ui.show_df(df.head(200), height=300)
    c1, c2 = st.columns(2)
    c1.download_button("⬇️ CSV", E.to_csv_bytes(df), f"{t}.csv", "text/csv", width="stretch")
    c2.download_button("⬇️ Excel", E.to_xlsx_bytes({t: df}), f"{t}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
with tabs[2]:
    label = st.text_input("Backup label", "manual", max_chars=20)
    if st.button("Create backup now", type="primary"):
        path = bk.create_backup(user, label)
        st.success(f"Backup saved: data/backups/{path.name}")
    backups = bk.list_backups()
    st.markdown("**Available backups**")
    if not backups:
        ui.empty_state("No backups yet.", "💾")
    else:
        pick = st.selectbox("Backup", [b.name for b in backups])
        if st.checkbox("I understand this replaces the current database (a safety backup is made first)") and st.button("Restore selected backup"):
            bk.restore_backup(user, next(b for b in backups if b.name == pick))
            st.success("Restored. Reload the page.")
    st.markdown("**Reset to the original demo dataset**")
    if bk.PRISTINE_DB.exists() and st.checkbox("Yes, reset all data to the original demo dataset") and st.button("Reset demo data"):
        bk.restore_backup(user, bk.PRISTINE_DB)
        st.success("Demo data restored (passwords are back to the demo values). Reload the page.")
