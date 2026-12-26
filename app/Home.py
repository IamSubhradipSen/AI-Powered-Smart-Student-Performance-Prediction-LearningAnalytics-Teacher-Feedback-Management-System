"""Streamlit entry point:  streamlit run app/Home.py   (or just double-click run.bat)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # lets pages import ``src`` and ``app``
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from app import auth, config, ui  # noqa: E402

st.set_page_config(page_title=config.APP_TITLE, page_icon="🎓", layout="wide", initial_sidebar_state="expanded")

PAGES = {
    "student": {
        "My dashboard": [("student/dashboard.py", "Overview", "🏠"), ("student/academics.py", "Academic performance", "📘"),
                         ("student/attendance.py", "Attendance", "🗓️"), ("student/feedback.py", "Teacher feedback", "💬"),
                         ("student/curriculum.py", "Curriculum & credits", "🎓")],
        "Smart tools": [("student/progress.py", "Progress & predictions", "📈"), ("student/study_planner.py", "Study planner", "📝"),
                        ("student/ai_assistant.py", "AI study assistant", "🤖")],
    },
    "teacher": {
        "Classroom": [("teacher/dashboard.py", "Overview", "🏠"), ("teacher/student_search.py", "Student search", "🔎"),
                      ("teacher/performance.py", "Academic performance", "📘"), ("teacher/marks_entry.py", "Marks & attendance entry", "✏️"),
                      ("teacher/feedback.py", "Feedback management", "💬")],
        "Analytics & AI": [("teacher/analytics.py", "Class analytics", "📊"), ("teacher/risk.py", "Risk & predictions", "🧭"),
                           ("teacher/ai_assistant.py", "AI teaching assistant", "🤖"), ("teacher/agents.py", "Agents & approvals", "🧩"),
                           ("teacher/reports.py", "Reports & exports", "🧾")],
    },
    "admin": {
        "Administration": [("admin/dashboard.py", "Overview", "🏠"), ("admin/users.py", "Users & accounts", "👥"),
                           ("admin/subjects.py", "Subjects & assignments", "📚"), ("admin/semesters.py", "Semesters & rules", "🗓️"),
                           ("admin/curriculum.py", "Curriculum structure", "🎓"), ("admin/assessments.py", "Assessment templates", "🧮")],
        "Data & AI": [("admin/records.py", "Academic & feedback records", "🗃️"), ("admin/dataset.py", "Datasets & backups", "💾"),
                      ("admin/knowledge_base.py", "Knowledge base (RAG)", "📚"), ("admin/ml_models.py", "ML models", "🧠"), ("admin/audit.py", "Audit log & agents", "🔍")],
    },
}


def _page(path: str, title: str, icon: str) -> st.Page:
    return st.Page(path, title=title, icon=icon, url_path=path.replace("/", "_").replace(".py", ""))


user = auth.current_user()
if user is None:
    ui.inject_theme(None)
    page = st.navigation([st.Page(auth.login_page, title="Sign in", url_path="login")], position="hidden")
else:
    ui.inject_theme(user.role)
    auth.render_sidebar_user(user)
    account = st.Page("account.py", title="My account", icon="👤", url_path="account")
    if user.must_change_password:
        st.sidebar.warning("Please set a new password to continue.")
        page = st.navigation([account], position="hidden")
    else:
        sections = {name: [_page(*p) for p in pages] for name, pages in PAGES[user.role].items()}
        sections["Account"] = [account]
        page = st.navigation(sections)
page.run()
