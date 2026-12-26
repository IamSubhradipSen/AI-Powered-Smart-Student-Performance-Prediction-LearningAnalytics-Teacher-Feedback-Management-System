import json

import pytest

from src.authentication.access import AccessDeniedError
from src.llm import assistant, context, provider as P
from tests.conftest import make_user


def test_provider_selection_from_environment():
    assert P.get_provider({}).name == "demo"
    assert P.get_provider({"ANTHROPIC_API_KEY": "k"}).name == "anthropic"
    assert P.get_provider({"OPENAI_API_KEY": "k"}).name == "openai"
    assert P.get_provider({"LLM_PROVIDER": "demo", "ANTHROPIC_API_KEY": "k"}).name == "demo"
    assert P.get_provider({"LLM_PROVIDER": "openai", "ANTHROPIC_API_KEY": "k"}).name == "demo"   # requested provider has no key


def test_no_hardcoded_credentials_in_source():
    import pathlib, re
    for f in pathlib.Path("src").rglob("*.py"):
        assert not re.search(r"sk-[A-Za-z0-9]{20,}", f.read_text(encoding="utf-8")), f


def test_response_validation():
    assert P.validate_response("  hello  ") == "hello"
    for bad in (None, 5, "", "   ", "x"):
        with pytest.raises(P.LLMError):
            P.validate_response(bad)
    assert len(P.validate_response("word " * 5000)) <= P.MAX_RESPONSE_CHARS + 5
    assert "\x00" not in P.validate_response("ab\x00cd")


class FailingProvider(P.LLMProvider):
    name = "anthropic"
    def complete(self, system, messages, max_tokens=800):
        raise P.LLMError("Could not reach the AI service.")


class EchoProvider(P.LLMProvider):
    name = "openai"
    last = None
    def complete(self, system, messages, max_tokens=800):
        EchoProvider.last = (system, messages)
        return "A fine answer from the model."


def test_api_failure_falls_back_to_demo_without_crashing(tconn):
    r = assistant.ask_student(tconn, make_user("student"), "Explain my results", provider=FailingProvider())
    assert r.mode == "demo" and r.used_fallback and "Could not reach" in r.notice and "CGPA" in r.text


def test_http_errors_are_wrapped(monkeypatch):
    import urllib.error
    def boom(*a, **k): raise urllib.error.URLError("down")
    monkeypatch.setattr(P.urllib.request, "urlopen", boom)
    with pytest.raises(P.LLMError):
        P.AnthropicProvider("k").complete("s", [{"role": "user", "content": "q"}])


def test_remote_calls_use_mocked_http_and_parse_both_formats(monkeypatch):
    monkeypatch.setattr(P, "_post_json", lambda url, h, payload, timeout=40: {"content": [{"type": "text", "text": "hi there"}]})
    assert P.AnthropicProvider("k").complete("s", [{"role": "user", "content": "q"}]) == "hi there"
    monkeypatch.setattr(P, "_post_json", lambda url, h, payload, timeout=40: {"choices": [{"message": {"content": "hello"}}]})
    assert P.OpenAICompatibleProvider("k").complete("s", [{"role": "user", "content": "q"}]) == "hello"
    monkeypatch.setattr(P, "_post_json", lambda *a, **k: {"unexpected": 1})
    with pytest.raises(P.LLMError):
        P.OpenAICompatibleProvider("k").complete("s", [])


def test_student_context_contains_no_personal_identifiers(tconn):
    me = make_user("student")
    ctx = json.dumps(context.student_context(tconn, me, "STU0001"))
    row = tconn.execute("SELECT full_name, email, roll_number FROM students WHERE student_id='STU0001'").fetchone()
    for secret in (row["full_name"], row["email"], row["roll_number"], "STU0001", "Priya", "U_STU0001"):
        assert secret not in ctx
    sent = assistant.ask_student(tconn, me, "Explain my results", provider=EchoProvider())
    assert sent.mode == "openai" and sent.text.startswith("A fine answer")
    payload = json.dumps(EchoProvider.last)
    assert "STU0001" not in payload and row["email"] not in payload and row["full_name"] not in payload


def test_class_context_is_aggregated_only(tconn):
    ctx = json.dumps(context.class_context(tconn, make_user("teacher"), "A"))
    names = [r[0] for r in tconn.execute("SELECT full_name FROM students LIMIT 20")]
    assert not any(n in ctx for n in names) and "STU00" not in ctx


def test_role_enforcement_and_input_validation(tconn):
    with pytest.raises(AccessDeniedError):
        assistant.ask_student(tconn, make_user("teacher"), "hi")
    with pytest.raises(AccessDeniedError):
        assistant.ask_teacher(tconn, make_user("student"), "hi")
    with pytest.raises(ValueError):
        assistant.ask_student(tconn, make_user("student"), "   ")
    with pytest.raises(ValueError):
        assistant.ask_student(tconn, make_user("student"), "x" * 1001)


def test_demo_answers_cover_main_intents(tconn):
    me = make_user("student")
    for q, needle in [("Make a revision plan", "revision plan"), ("Which subjects should I focus on?", "focus"), ("How is my attendance?", "attendance"),
                      ("What will my next semester look like?", "estimate"), ("Explain overfitting", "Overfitting"), ("what is my cgpa", "CGPA")]:
        assert needle.lower() in assistant.ask_student(tconn, me, q).text.lower(), q
    t = make_user("teacher")
    assert "Draft" in assistant.ask_teacher(tconn, t, "Draft a class performance report", "A").text or "report" in assistant.ask_teacher(tconn, t, "Draft a class performance report", "A").text.lower()


def test_assistant_never_reads_other_students(tconn):
    ctx = context.student_context(tconn, make_user("student"), "STU0001")
    assert ctx["subjects"] and all(isinstance(s["total"], float) for s in ctx["subjects"])
    from src.authentication.access import AccessDeniedError
    with pytest.raises(AccessDeniedError):
        context.student_context(tconn, make_user("student"), "STU0002")
