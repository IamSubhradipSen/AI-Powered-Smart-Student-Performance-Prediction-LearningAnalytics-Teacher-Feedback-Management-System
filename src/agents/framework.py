"""Controlled agent framework.

* Agents can only use registered TOOLS; every tool call checks the caller's role and goes through the
  authorised service layer (so student/teacher data isolation still applies).
* Every run is recorded in ``agent_runs`` (inputs, tool trace, outcome) and ``audit_log``.
* Agents never write marks, grades or official records. The only thing they can write is a *proposal*
  (status 'pending'), which a human teacher/admin must approve or reject.
"""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field
from typing import Any, Callable

import pandas as pd

from src.authentication import access
from src.authentication.access import AccessDeniedError
from src.authentication.service import AuthUser
from src.database.audit import record_audit, utc_now_iso

PROPOSAL_TYPES = {"extra_support": "Offer extra academic support", "attendance_follow_up": "Follow up on attendance",
                  "schedule_meeting": "Schedule a meeting", "review_feedback": "Review recent feedback"}
STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,20}$")


class AgentError(Exception):
    """Safe-to-display agent failure."""


@dataclass
class AgentResult:
    agent: str
    summary: str
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)
    proposal_ids: list[int] = field(default_factory=list)
    trace: list[dict[str, Any]] = field(default_factory=list)
    run_id: int | None = None


class ToolBox:
    def __init__(self, conn: sqlite3.Connection, user: AuthUser, agent: str, tools: dict[str, tuple[Callable[..., Any], set[str]]]):
        self.conn, self.user, self.agent, self._tools = conn, user, agent, tools
        self.trace: list[dict[str, Any]] = []
        self.proposal_ids: list[int] = []

    def call(self, name: str, **kwargs: Any) -> Any:
        if name not in self._tools:
            raise AgentError(f"Tool '{name}' is not available to this agent.")
        func, roles = self._tools[name]
        entry = {"tool": name, "args": {k: (v if isinstance(v, (str, int, float, type(None))) else type(v).__name__) for k, v in kwargs.items()},
                 "at": utc_now_iso(), "ok": False}
        self.trace.append(entry)
        if self.user.role not in roles:
            entry["error"] = "role not allowed"
            raise AccessDeniedError(f"Your role cannot use the '{name}' tool.")
        try:
            result = func(self, **kwargs)
        except Exception as exc:
            entry["error"] = type(exc).__name__
            raise
        entry["ok"] = True
        return result


# ---------------------------------------------------------------------------------- tools
def _t_profile(tb: ToolBox, student_id: str):
    from src.services import academics
    return academics.student_profile(tb.conn, tb.user, student_id)


def _t_results(tb: ToolBox, student_id: str, semester_id: int | None = None):
    from src.services import academics
    return academics.subject_results(tb.conn, tb.user, student_id, semester_id)


def _t_attendance(tb: ToolBox, student_id: str, semester_id: int | None = None):
    from src.services import academics
    return academics.attendance(tb.conn, tb.user, student_id, semester_id)


def _t_att_trend(tb: ToolBox, student_id: str, semester_id: int):
    from src.services import academics
    return academics.attendance_trend(tb.conn, tb.user, student_id, semester_id)


def _t_feedback(tb: ToolBox, student_id: str):
    from src.services import academics
    return academics.feedback(tb.conn, tb.user, student_id)


def _t_forecast(tb: ToolBox, student_id: str):
    from src.ml import predict
    return predict.next_semester_outlook(tb.conn, tb.user, student_id, save=False, explain=True)


def _t_weak(tb: ToolBox, student_id: str, semester_id: int | None = None):
    from src.recommendations import study_plan
    return study_plan.weak_subjects(tb.conn, tb.user, student_id, semester_id)


def _t_plan(tb: ToolBox, weak_df: pd.DataFrame, weekly_hours: float = 14.0):
    from src.recommendations import study_plan
    return study_plan.build_plan(weak_df, weekly_hours)


def _t_cohort_results(tb: ToolBox, section: str | None = None, semester_id: int | None = None):
    from src.services import academics
    return academics.cohort_subject_results(tb.conn, tb.user, section, semester_id)


def _t_cohort_outlook(tb: ToolBox, section: str | None = None):
    from src.ml import predict
    return predict.cohort_outlook(tb.conn, tb.user, section)


def _t_propose(tb: ToolBox, student_id: str, proposal_type: str, description: str):
    """The ONLY write an agent can make: a pending recommendation awaiting human approval."""
    if proposal_type not in PROPOSAL_TYPES:
        raise AgentError("Unknown proposal type.")
    access.require_student_access(tb.conn, tb.user, student_id)
    dup = tb.conn.execute("SELECT proposal_id FROM agent_proposals WHERE student_id=? AND proposal_type=? AND status='pending'",
                          (student_id, proposal_type)).fetchone()
    if dup:  # do not pile up identical pending proposals
        return int(dup[0])
    cur = tb.conn.execute("INSERT INTO agent_proposals(run_id, student_id, proposal_type, description, status, created_by, created_at) "
                          "VALUES (NULL,?,?,?, 'pending', ?, ?)", (student_id, proposal_type, description[:400], tb.user.user_id, utc_now_iso()))
    tb.proposal_ids.append(int(cur.lastrowid))
    return int(cur.lastrowid)


ALL = {"student", "teacher", "admin"}
STAFF = {"teacher", "admin"}
TOOLS: dict[str, tuple[Callable[..., Any], set[str]]] = {
    "get_profile": (_t_profile, ALL), "get_results": (_t_results, ALL), "get_attendance": (_t_attendance, ALL),
    "get_attendance_trend": (_t_att_trend, ALL), "get_feedback": (_t_feedback, ALL), "get_forecast": (_t_forecast, ALL),
    "get_weak_subjects": (_t_weak, ALL), "build_plan": (_t_plan, ALL), "get_cohort_results": (_t_cohort_results, STAFF),
    "get_cohort_outlook": (_t_cohort_outlook, STAFF), "propose_action": (_t_propose, STAFF),
}


# ---------------------------------------------------------------------------------- registry + runner
@dataclass
class AgentSpec:
    name: str
    title: str
    description: str
    roles: set[str]
    run: Callable[[ToolBox, dict[str, Any]], AgentResult]


REGISTRY: dict[str, AgentSpec] = {}


def register(spec: AgentSpec) -> None:
    REGISTRY[spec.name] = spec


def _validate_inputs(inputs: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for k, v in inputs.items():
        if k == "student_id":
            if not isinstance(v, str) or not STUDENT_ID_RE.match(v):
                raise AgentError("Invalid student identifier.")
        elif k == "section":
            if v not in (None, "All", "A", "B", "C", "D"):
                raise AgentError("Invalid section.")
        elif k == "semester_id":
            if v is not None:
                if not isinstance(v, int) or not (1 <= v <= 20):
                    raise AgentError("Invalid semester.")
        elif k in ("top_n",):
            if not isinstance(v, int) or not (1 <= v <= 100):
                raise AgentError("Invalid number.")
        elif k in ("weekly_hours",):
            if not isinstance(v, (int, float)) or not (3 <= v <= 60):
                raise AgentError("Weekly hours must be between 3 and 60.")
        elif k == "scope":
            if v not in ("student", "class"):
                raise AgentError("Invalid scope.")
        else:
            raise AgentError(f"Unexpected input: {k}")
        clean[k] = v
    return clean


def run_agent(conn: sqlite3.Connection, user: AuthUser, name: str, use_llm: bool = False, **inputs: Any) -> AgentResult:
    spec = REGISTRY.get(name)
    if spec is None:
        raise AgentError("Unknown agent.")
    if user.role not in spec.roles:
        raise AccessDeniedError(f"The {spec.title} is not available for your role.")
    clean = _validate_inputs(inputs)
    tb = ToolBox(conn, user, name, TOOLS)
    status, result = "completed", None
    try:
        result = spec.run(tb, clean)
        if use_llm:
            result.summary = _polish(result.summary)
    except (AccessDeniedError, AgentError):
        status = "denied_or_invalid"
        raise
    except Exception as exc:
        status = "failed"
        raise AgentError("The agent could not finish. Please try again or contact an administrator.") from exc
    finally:
        out_json = json.dumps({"summary_chars": len(result.summary)} if result else {}, default=str)
        cur = conn.execute("INSERT INTO agent_runs(agent, actor_user_id, target, input_json, output_json, tools_json, status, created_at) "
                           "VALUES (?,?,?,?,?,?,?,?)",
                           (name, user.user_id, str(clean.get("student_id") or clean.get("section") or "class"), json.dumps(clean, default=str),
                            out_json, json.dumps(tb.trace), status, utc_now_iso()))
        run_id = int(cur.lastrowid)
        if tb.proposal_ids:
            conn.executemany("UPDATE agent_proposals SET run_id=? WHERE proposal_id=?", [(run_id, p) for p in tb.proposal_ids])
        record_audit(conn, user.user_id, f"agent_run_{status}", "agent_runs", str(run_id), {"agent": name, "tools": len(tb.trace)})
        conn.commit()
    result.trace, result.proposal_ids, result.run_id = tb.trace, tb.proposal_ids, run_id
    return result


def _polish(text: str) -> str:
    """Optionally let a configured LLM tighten the wording. Numbers come from the draft; failures keep the draft."""
    from src.llm.provider import DemoProvider, LLMError, get_provider, validate_response
    provider = get_provider()
    if isinstance(provider, DemoProvider):
        return text
    try:
        out = provider.complete("Rewrite the following academic summary clearly and concisely in Markdown. Keep every number exactly as given. "
                                "Do not add facts, labels or recommendations about discipline.", [{"role": "user", "content": text}], 700)
        return validate_response(out)
    except LLMError:
        return text


# ---------------------------------------------------------------------------------- human approval
def list_proposals(conn: sqlite3.Connection, user: AuthUser, status: str | None = "pending") -> pd.DataFrame:
    if user.role not in STAFF:
        raise AccessDeniedError("Staff only.")
    df = pd.read_sql_query(
        "SELECT p.proposal_id, p.student_id, s.full_name, p.proposal_type, p.description, p.status, p.created_by, p.created_at, "
        "p.decided_by, p.decided_at, p.decision_note FROM agent_proposals p LEFT JOIN students s USING(student_id) "
        + ("WHERE p.status=? " if status else "") + "ORDER BY p.proposal_id DESC", conn, params=[status] if status else [])
    if user.role == "teacher" and not df.empty:
        ok = set(access.accessible_student_ids(conn, user))
        df = df[df["student_id"].isin(ok)]
    return df.reset_index(drop=True)


def decide_proposal(conn: sqlite3.Connection, user: AuthUser, proposal_id: int, approve: bool, note: str = "") -> None:
    """Human decision. Approval records the decision only; nothing is changed automatically."""
    if user.role not in STAFF:
        raise AccessDeniedError("Only teachers or administrators can decide on proposals.")
    row = conn.execute("SELECT student_id, status FROM agent_proposals WHERE proposal_id=?", (proposal_id,)).fetchone()
    if row is None:
        raise AgentError("Unknown proposal.")
    access.require_student_access(conn, user, row["student_id"])
    if row["status"] != "pending":
        raise AgentError("This proposal has already been decided.")
    conn.execute("UPDATE agent_proposals SET status=?, decided_by=?, decided_at=?, decision_note=? WHERE proposal_id=?",
                 ("approved" if approve else "rejected", user.user_id, utc_now_iso(), note[:300], proposal_id))
    record_audit(conn, user.user_id, "proposal_approved" if approve else "proposal_rejected", "agent_proposals", str(proposal_id))
    conn.commit()


def run_history(conn: sqlite3.Connection, user: AuthUser, limit: int = 100) -> pd.DataFrame:
    sql = ("SELECT run_id, agent, actor_user_id, target, status, created_at, tools_json FROM agent_runs "
           + ("" if user.role == "admin" else "WHERE actor_user_id=? ") + "ORDER BY run_id DESC LIMIT ?")
    return pd.read_sql_query(sql, conn, params=([] if user.role == "admin" else [user.user_id]) + [limit])
