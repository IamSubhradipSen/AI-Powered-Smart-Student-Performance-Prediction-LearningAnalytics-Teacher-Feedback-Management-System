"""Admin: students, teachers and login accounts."""
from __future__ import annotations

import streamlit as st

from app import auth, ui
from src.services import admin_ops as ops

user = auth.require_role("admin")
ui.header("Users & accounts", "Create and deactivate accounts, reset passwords, manage students and teachers")
tabs = st.tabs(["Accounts", "Add student", "Add teacher", "Students & teachers"])


def show_temp(who: str, temp: str) -> None:
    st.success(f"Created. Share this temporary password with {who} - it is shown only once and must be changed at first sign-in.")
    st.code(temp)


with tabs[0]:
    with ui.db() as conn:
        acc = ops.list_accounts(conn, user)
    role = st.selectbox("Role", ["all", "student", "teacher", "admin"])
    q = st.text_input("Search username or name", max_chars=40).strip().lower()
    view = acc if role == "all" else acc[acc["role"] == role]
    if q:
        view = view[view["username"].str.lower().str.contains(q, regex=False) | view["name"].str.lower().str.contains(q, regex=False)]
    ui.show_df(view.drop(columns=["user_id"]), height=300)
    if not view.empty:
        uid = st.selectbox("Account", view["user_id"].tolist(), format_func=lambda i: f"{view.set_index('user_id').loc[i, 'username']} ({view.set_index('user_id').loc[i, 'role']})")
        active = bool(view.set_index("user_id").loc[uid, "is_active"])
        c1, c2 = st.columns(2)
        if active and c1.button("Deactivate account"):
            try:
                with ui.db() as conn:
                    ops.set_account_active(conn, user, uid, False)
                st.rerun()
            except ops.AdminError as exc:
                st.error(str(exc))
        if not active and c1.button("Activate account"):
            with ui.db() as conn:
                ops.set_account_active(conn, user, uid, True)
            st.rerun()
        confirm = c2.checkbox("I confirm the password reset")
        if c2.button("Reset password", disabled=not confirm):
            with ui.db() as conn:
                temp = ops.reset_password(conn, user, uid)
            show_temp("the user", temp)
with tabs[1]:
    with st.form("new_student", clear_on_submit=False):
        name = st.text_input("Full name", max_chars=80)
        email = st.text_input("Email", max_chars=120)
        roll = st.text_input("Registration / roll number", max_chars=30)
        c1, c2, c3 = st.columns(3)
        branch = c1.text_input("Branch", "B.Tech Data Science")
        section = c2.selectbox("Section", ["A", "B", "C", "D"])
        year = c3.number_input("Admission year", 2000, 2100, 2024)
        sem = st.number_input("Current semester", 1, 8, 1)
        uname = st.text_input("Username", max_chars=32)
        ok = st.form_submit_button("Create student", type="primary")
    if ok:
        try:
            with ui.db() as conn:
                sid, temp = ops.create_student(conn, user, name, email, roll, branch, section, int(year), int(sem), uname)
            st.success(f"Student {sid} created.")
            show_temp(name, temp)
        except (ops.AdminError, Exception) as exc:
            st.error(str(exc) if isinstance(exc, ops.AdminError) else "Could not create the student (check for duplicate values).")
with tabs[2]:
    with st.form("new_teacher"):
        name = st.text_input("Full name", max_chars=80, key="tn")
        email = st.text_input("Email", max_chars=120, key="te")
        dept = st.text_input("Department", "SCOPE")
        uname = st.text_input("Username", max_chars=32, key="tu")
        ok = st.form_submit_button("Create teacher", type="primary")
    if ok:
        try:
            with ui.db() as conn:
                tid, temp = ops.create_teacher(conn, user, name, email, dept, uname)
            st.success(f"Teacher {tid} created.")
            show_temp(name, temp)
        except (ops.AdminError, Exception) as exc:
            st.error(str(exc) if isinstance(exc, ops.AdminError) else "Could not create the teacher (check for duplicate values).")
with tabs[3]:
    import pandas as pd
    with ui.db() as conn:
        sdf = pd.read_sql_query("SELECT student_id, roll_number, full_name, section, branch, current_semester, is_active FROM students ORDER BY student_id", conn)
        tdf = pd.read_sql_query("SELECT teacher_id, full_name, email, department, is_active FROM teachers ORDER BY teacher_id", conn)
    st.markdown("**Students**")
    ui.show_df(sdf, height=260)
    st.markdown("**Teachers**")
    ui.show_df(tdf, height=220)
    kind = st.radio("Change record status for", ["student", "teacher"], horizontal=True)
    ids = sdf["student_id"].tolist() if kind == "student" else tdf["teacher_id"].tolist()
    pid = st.selectbox("Record", ids)
    c1, c2 = st.columns(2)
    if c1.button("Mark inactive"):
        with ui.db() as conn:
            ops.set_person_active(conn, user, kind, pid, False)
        st.rerun()
    if c2.button("Mark active"):
        with ui.db() as conn:
            ops.set_person_active(conn, user, kind, pid, True)
        st.rerun()
    st.caption("Inactive students and teachers cannot sign in and are hidden from teacher views. Records are never deleted.")
