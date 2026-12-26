"""Account page: profile summary and password change (all roles)."""
from __future__ import annotations

import streamlit as st

from app import auth, config
from src.authentication import service
from src.authentication.service import AuthError, PasswordPolicyError
from src.database.connection import db_session

user = auth.require_login()

st.header("My account")
st.write(f"**Name:** {user.display_name}")
st.write(f"**Role:** {config.ROLE_LABELS.get(user.role, user.role)}")
st.write(f"**Username:** {user.username}")

st.subheader("Change password")
st.caption("At least 8 characters with upper-case, lower-case, a digit and a special character.")
with st.form("change_password_form", clear_on_submit=True):
    current = st.text_input("Current password", type="password", max_chars=128)
    new = st.text_input("New password", type="password", max_chars=128)
    confirm = st.text_input("Confirm new password", type="password", max_chars=128)
    submitted = st.form_submit_button("Update password", type="primary")

if submitted:
    try:
        with db_session() as conn:
            service.change_password(conn, user, current, new, confirm)
        st.success("Password updated.")
    except PasswordPolicyError as exc:
        for problem in exc.problems:
            st.error(problem)
    except AuthError as exc:
        st.error(str(exc))
