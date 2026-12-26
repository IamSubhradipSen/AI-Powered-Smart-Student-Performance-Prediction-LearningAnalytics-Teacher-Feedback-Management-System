"""End-to-end UI tests through app/Home.py (login, navigation, sign-out, forced password change)."""
import sqlite3
from pathlib import Path

from streamlit.proto.TextInput_pb2 import TextInput
from streamlit.testing.v1 import AppTest

HOME = str(Path(__file__).resolve().parents[1] / "app" / "Home.py")


def _start():
    at = AppTest.from_file(HOME, default_timeout=90)
    at.run()
    return at


def _login(at, username, password):
    at.text_input[0].set_value(username)
    at.text_input[1].set_value(password)
    at.button[0].click()
    at.run()
    return at


def _page_text(at):
    return " ".join(m.value for m in at.markdown)


def _is_login(at):
    return [t.label for t in at.text_input] == ["Username", "Password"]


def test_login_screen_shown_when_signed_out(trained_db):
    at = _start()
    assert not at.exception and _is_login(at)
    assert at.text_input[1].proto.type == TextInput.PASSWORD


def test_wrong_password_shows_generic_error(trained_db):
    at = _login(_start(), "student001", "Wrong@123")
    assert not at.exception and any("Invalid username or password" in e.value for e in at.error)


def test_student_login_shows_student_dashboard_and_signout_works(trained_db):
    at = _login(_start(), "student001", "Student@123")
    assert not at.exception
    assert "Hello, Priya" in _page_text(at)
    assert "Student@123" not in _page_text(at) and "pbkdf2" not in _page_text(at).lower()
    next(b for b in at.sidebar.button if b.label == "Sign out").click()
    at.run()
    assert _is_login(at)


def test_teacher_and_admin_land_on_their_own_portals(trained_db):
    t = _login(_start(), "teacher01", "Teacher@123")
    assert not t.exception and "Welcome," in _page_text(t) and "Hello, " not in _page_text(t)
    a = _login(_start(), "admin", "Admin@123")
    assert not a.exception and "Administration overview" in _page_text(a)


def test_deactivated_user_is_signed_out_on_next_interaction(trained_db):
    at = _login(_start(), "student001", "Student@123")
    c = sqlite3.connect(trained_db); c.execute("UPDATE users SET is_active=0 WHERE username='student001'"); c.commit(); c.close()
    at.run()
    assert _is_login(at) and any("no longer active" in i.value for i in at.info)


def test_forced_password_change_shows_only_account_page(trained_db):
    from src.services import admin_ops
    from tests.conftest import make_user
    c = sqlite3.connect(trained_db); c.row_factory = sqlite3.Row; c.execute("PRAGMA foreign_keys=ON")
    _, temp = admin_ops.create_teacher(c, make_user("admin"), "Fresh Teacher", "fresh@x.edu", "SCOPE", "fresh.teacher")
    c.close()
    at = _login(_start(), "fresh.teacher", temp)
    assert not at.exception
    assert any("My account" in h.value for h in at.header)                   # account page only
    assert any("new password" in w.value.lower() for w in at.sidebar.warning)
    assert "Welcome," not in _page_text(at)                                  # no portal content


def test_dark_mode_toggle_changes_theme_without_error(trained_db):
    at = _login(_start(), "student001", "Student@123")
    toggle = next(t for t in at.sidebar.toggle if t.label == "Dark mode")
    toggle.set_value(True)
    at.run()
    assert not at.exception and at.session_state["dark_mode"] is True
