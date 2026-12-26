"""Streamlit session handling for authentication.

The session stores only an ``AuthUser`` (no password hash). Each rerun it is
re-validated against the database, so deactivating an account signs the person
out on their next interaction, and sessions expire after an idle timeout.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import streamlit as st

from app import config
from src.authentication import service
from src.authentication.service import AuthError, AuthUser
from src.database.connection import db_session

_USER_KEY = "auth_user"
_ACTIVITY_KEY = "auth_last_activity"
_NOTICE_KEY = "auth_notice"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _clear_session() -> None:
    for key in (_USER_KEY, _ACTIVITY_KEY):
        st.session_state.pop(key, None)


def current_user() -> AuthUser | None:
    """Return the signed-in user, or None (also handles timeout/deactivation)."""
    user: AuthUser | None = st.session_state.get(_USER_KEY)
    if user is None:
        return None
    last = st.session_state.get(_ACTIVITY_KEY)
    if last is None or _now() - last > timedelta(minutes=config.SESSION_TIMEOUT_MINUTES):
        with db_session() as conn:
            service.record_logout(conn, user, reason="session_timeout")
        _clear_session()
        st.session_state[_NOTICE_KEY] = "Your session expired. Please sign in again."
        return None
    with db_session() as conn:
        fresh = service.load_active_user(conn, user.user_id)
    if fresh is None:
        _clear_session()
        st.session_state[_NOTICE_KEY] = "Your account is no longer active."
        return None
    st.session_state[_USER_KEY] = fresh
    st.session_state[_ACTIVITY_KEY] = _now()
    return fresh


def logout() -> None:
    user: AuthUser | None = st.session_state.get(_USER_KEY)
    if user is not None:
        with db_session() as conn:
            service.record_logout(conn, user)
    _clear_session()


def require_login() -> AuthUser:
    """Call at the top of every protected page. Stops the page if not signed in."""
    user = current_user()
    if user is None:
        st.warning("Please sign in to continue.")
        st.stop()
    return user


def require_role(*roles: str) -> AuthUser:
    """Call at the top of every role-specific page (defence in depth)."""
    user = require_login()
    if user.role not in roles:
        st.error("You do not have permission to view this page.")
        st.stop()
    return user


def login_page() -> None:
    st.title("🎓 " + config.APP_TITLE)
    st.caption("Sign in with your student, teacher or administrator account.")
    notice = st.session_state.pop(_NOTICE_KEY, None)
    if notice:
        st.info(notice)
    with st.form("login_form", clear_on_submit=False):
        username = st.text_input("Username", max_chars=64)
        password = st.text_input("Password", type="password", max_chars=128)
        submitted = st.form_submit_button("Sign in", type="primary")
    if not submitted:
        return
    try:
        with db_session() as conn:
            user = service.authenticate(conn, username, password)
    except AuthError as exc:
        st.error(str(exc))
        return
    st.session_state[_USER_KEY] = user
    st.session_state[_ACTIVITY_KEY] = _now()
    st.rerun()


def render_sidebar_user(user: AuthUser) -> None:
    with st.sidebar:
        st.markdown(f"**{user.display_name}**")
        st.caption(f"{config.ROLE_LABELS.get(user.role, user.role)} · {user.username}")
        st.toggle("Dark mode", key="dark_mode")
        if st.button("Sign out", width="stretch"):
            logout()
            st.rerun()
