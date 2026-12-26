"""Every portal page must run without an exception for its role (headless Streamlit)."""
from datetime import datetime, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.authentication.service import AuthUser

APP = Path(__file__).resolve().parents[1] / "app"
USERS = {
    "student": AuthUser("U_STU0001", "student001", "student", "Priya Sharma", student_id="STU0001"),
    "teacher": AuthUser("U_TCH002", "teacher02", "teacher", "Teacher 2", teacher_id="TCH002"),
    "admin": AuthUser("U_ADMIN", "admin", "admin", "Administrator"),
}
PAGES = {role: sorted(p.name for p in (APP / role).glob("*.py") if p.name != "__init__.py") for role in USERS}


def _run(role: str, page: str) -> AppTest:
    at = AppTest.from_file(str(APP / role / page), default_timeout=90)
    at.session_state["auth_user"] = USERS[role]
    at.session_state["auth_last_activity"] = datetime.now(timezone.utc)
    at.run()
    return at


@pytest.mark.parametrize("role,page", [(r, p) for r, ps in PAGES.items() for p in ps])
def test_page_renders(smoke_env, role, page):
    at = _run(role, page)
    assert not at.exception, [e.value for e in at.exception][:2]


@pytest.mark.parametrize("role,other", [("student", "teacher"), ("teacher", "admin"), ("student", "admin")])
def test_pages_refuse_wrong_role(smoke_env, role, other):
    """Defence in depth: opening another role's page shows a permission error and no data."""
    for page in PAGES[other][:3]:
        at = AppTest.from_file(str(APP / other / page), default_timeout=60)
        at.session_state["auth_user"] = USERS[role]
        at.session_state["auth_last_activity"] = datetime.now(timezone.utc)
        at.run()
        assert not at.exception
        assert any("permission" in e.value.lower() for e in at.error), f"{other}/{page} did not refuse a {role}"
