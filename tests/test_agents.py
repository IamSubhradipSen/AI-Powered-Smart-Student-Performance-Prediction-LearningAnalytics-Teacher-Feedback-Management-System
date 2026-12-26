import hashlib

import pytest

from src import agents
from src.agents import framework as fw
from src.authentication import access
from src.authentication.access import AccessDeniedError
from tests.conftest import make_user


def _snapshot(conn):
    """Hash of every official record an agent must never touch."""
    h = hashlib.sha256()
    for t in ("subject_results", "semester_results", "assessment_scores", "attendance", "teacher_feedback", "users", "students"):
        for r in conn.execute(f"SELECT * FROM {t} ORDER BY 1, 2"):
            h.update(repr(tuple(r)).encode())
    return h.hexdigest()


def test_six_agents_registered():
    assert set(agents.REGISTRY) == {"academic_analysis", "study_planning", "attendance_monitoring", "teacher_support", "risk_analysis", "report_generation"}


def test_agents_never_modify_official_records(tconn):
    before = _snapshot(tconn)
    s, t = make_user("student"), make_user("teacher")
    for name, user, kw in [("academic_analysis", s, dict(student_id="STU0001")), ("study_planning", s, dict(student_id="STU0001")),
                           ("attendance_monitoring", s, dict(student_id="STU0001")), ("report_generation", s, dict(student_id="STU0001")),
                           ("teacher_support", t, dict(section="A")), ("risk_analysis", t, dict(section="A")),
                           ("attendance_monitoring", t, dict(section="A")), ("report_generation", t, dict(scope="class", section="A"))]:
        res = agents.run_agent(tconn, user, name, **kw)
        assert res.summary and res.run_id
    assert _snapshot(tconn) == before


def test_tool_registry_has_exactly_one_write_tool_and_it_only_proposes():
    write_tools = [n for n in fw.TOOLS if n.startswith(("set_", "update_", "save_", "delete_", "write_", "propose"))]
    assert write_tools == ["propose_action"]
    assert fw.TOOLS["propose_action"][1] == {"teacher", "admin"}
    assert set(fw.PROPOSAL_TYPES) == {"extra_support", "attendance_follow_up", "schedule_meeting", "review_feedback"}


def test_permission_checks_apply_to_every_agent_and_tool(tconn):
    s = make_user("student")
    with pytest.raises(AccessDeniedError):
        agents.run_agent(tconn, s, "academic_analysis", student_id="STU0002")      # another student's data
    for name in ("teacher_support", "risk_analysis"):
        with pytest.raises(AccessDeniedError):
            agents.run_agent(tconn, s, name, section="A")
    t = make_user("teacher")
    allowed = set(access.accessible_student_ids(tconn, t))
    outsider = tconn.execute("SELECT student_id FROM students WHERE student_id NOT IN (%s) LIMIT 1" % ",".join("?" * len(allowed)), list(allowed)).fetchone() if len(allowed) < 100 else None
    tb = fw.ToolBox(tconn, s, "x", fw.TOOLS)
    with pytest.raises(AccessDeniedError):
        tb.call("propose_action", student_id="STU0001", proposal_type="extra_support", description="x")   # students cannot propose
    if outsider:
        tb2 = fw.ToolBox(tconn, t, "x", fw.TOOLS)
        with pytest.raises(AccessDeniedError):
            tb2.call("propose_action", student_id=outsider[0], proposal_type="extra_support", description="x")


@pytest.mark.parametrize("name,kwargs", [("academic_analysis", {"student_id": "x'; DROP TABLE users;--"}), ("academic_analysis", {"student_id": 5}),
                                        ("teacher_support", {"section": "Z"}), ("teacher_support", {"semester_id": 99}), ("risk_analysis", {"top_n": 0}),
                                        ("study_planning", {"student_id": "STU0001", "weekly_hours": 500}), ("academic_analysis", {"unexpected": 1})])
def test_inputs_are_validated(tconn, name, kwargs):
    user = make_user("teacher") if name in ("teacher_support", "risk_analysis") else make_user("student")
    with pytest.raises(agents.AgentError):
        agents.run_agent(tconn, user, name, **kwargs)
    assert tconn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 111


def test_unknown_agent_rejected(tconn):
    with pytest.raises(agents.AgentError):
        agents.run_agent(tconn, make_user("admin"), "launch_missiles")


def test_audit_trail_records_runs_tools_and_denials(tconn):
    s = make_user("student")
    res = agents.run_agent(tconn, s, "academic_analysis", student_id="STU0001")
    run = tconn.execute("SELECT * FROM agent_runs WHERE run_id=?", (res.run_id,)).fetchone()
    assert run["status"] == "completed" and "get_results" in run["tools_json"] and run["actor_user_id"] == s.user_id
    assert tconn.execute("SELECT 1 FROM audit_log WHERE action='agent_run_completed'").fetchone()
    with pytest.raises(AccessDeniedError):
        agents.run_agent(tconn, s, "academic_analysis", student_id="STU0002")
    assert tconn.execute("SELECT 1 FROM agent_runs WHERE status='denied_or_invalid'").fetchone()


def test_human_approval_flow(tconn):
    t = make_user("teacher")
    res = agents.run_agent(tconn, t, "risk_analysis", section="A")
    assert res.proposal_ids
    pending = agents.list_proposals(tconn, t, "pending")
    assert (pending["status"] == "pending").all() and len(pending) >= 1
    pid = int(pending.iloc[0]["proposal_id"])
    with pytest.raises(AccessDeniedError):
        agents.decide_proposal(tconn, make_user("student"), pid, True)
    agents.decide_proposal(tconn, t, pid, True, "will talk to the student")
    row = tconn.execute("SELECT * FROM agent_proposals WHERE proposal_id=?", (pid,)).fetchone()
    assert row["status"] == "approved" and row["decided_by"] == t.user_id and row["decision_note"]
    with pytest.raises(agents.AgentError):
        agents.decide_proposal(tconn, t, pid, False)                      # cannot be decided twice
    again = agents.run_agent(tconn, t, "risk_analysis", section="A")      # re-running does not pile up duplicates of pending items
    assert tconn.execute("SELECT COUNT(*) FROM (SELECT student_id, proposal_type FROM agent_proposals WHERE status='pending' GROUP BY 1,2 HAVING COUNT(*)>1)").fetchone()[0] == 0


def test_teacher_cannot_decide_on_students_outside_their_sections(tconn):
    t = make_user("teacher", teacher_id="TCHX7")
    tconn.execute("INSERT INTO teachers(teacher_id, full_name, email, department) VALUES ('TCHX7','X','x7@x.edu','SCOPE')")
    tconn.execute("INSERT INTO agent_proposals(student_id, proposal_type, description, status, created_by, created_at) VALUES ('STU0001','extra_support','x','pending','U_ADMIN','2026-01-01')")
    tconn.commit()
    pid = tconn.execute("SELECT MAX(proposal_id) FROM agent_proposals").fetchone()[0]
    with pytest.raises(AccessDeniedError):
        agents.decide_proposal(tconn, t, pid, True)


def test_agent_output_never_labels_students_or_promises_outcomes(tconn):
    res = agents.run_agent(tconn, make_user("teacher"), "risk_analysis", section="A")
    text = res.summary.lower()
    assert "estimate" in text and "review" in text
    for banned in ("will fail", "guaranteed", "disciplin", "punish"):
        assert banned not in text


def test_llm_polish_failure_keeps_draft(tconn, monkeypatch):
    from src.llm import provider as P
    class Bad(P.LLMProvider):
        name = "anthropic"
        def complete(self, *a, **k): raise P.LLMError("down")
    monkeypatch.setattr(P, "get_provider", lambda env=None: Bad())
    res = agents.run_agent(tconn, make_user("student"), "academic_analysis", use_llm=True, student_id="STU0001")
    assert "Academic analysis" in res.summary
