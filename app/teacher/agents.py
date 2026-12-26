"""Teacher: run controlled agents, approve/reject their proposals, view the audit trail."""
from __future__ import annotations

import streamlit as st

from app import auth, components, ui
from src import agents
from src.agents.framework import REGISTRY
from src.services import academics

user = auth.require_role("teacher")
ui.header("Agents & approvals", "Agents analyse data and make suggestions - you decide what happens")
ui.ensure_ml()
st.info("Agents can only read data you are authorised to see. They never change marks, grades or records. Anything they suggest waits here for your approval.")
tab1, tab2, tab3 = st.tabs(["Run an agent", "Approvals", "Run history"])
with tab1:
    staff_agents = {k: v for k, v in REGISTRY.items() if user.role in v.roles}
    name = st.selectbox("Agent", list(staff_agents), format_func=lambda k: staff_agents[k].title)
    st.caption(staff_agents[name].description)
    kwargs: dict = {}
    c1, c2 = st.columns(2)
    section = c1.selectbox("Section", components.section_options(user), key="ag_sec")
    with ui.db() as conn:
        students = academics.cohort_students(conn, user, section)
    needs_student = name in ("academic_analysis", "study_planning")
    scope = "class"
    if name == "report_generation":
        scope = c2.radio("Report for", ["class", "student"], horizontal=True)
    if needs_student or scope == "student":
        sid = st.selectbox("Student", students["student_id"].tolist(), format_func=lambda i: f"{i} - {students.set_index('student_id').loc[i, 'full_name']}") if not students.empty else None
        kwargs["student_id"] = sid
    elif name == "attendance_monitoring" or name in ("teacher_support", "risk_analysis", "report_generation"):
        kwargs["section"] = None if section == "All" else section
    if name == "report_generation":
        kwargs["scope"] = scope
    use_llm = st.checkbox("Polish wording with the configured AI model (if any)", value=False)
    if st.button("Run agent", type="primary") and (kwargs or name in ("teacher_support", "risk_analysis", "attendance_monitoring", "report_generation")):
        try:
            with ui.db() as conn:
                res = agents.run_agent(conn, user, name, use_llm=use_llm, **kwargs)
            st.markdown(res.summary)
            for title, df in res.tables.items():
                st.markdown(f"**{title}**")
                ui.show_df(df, height=260)
            if res.proposal_ids:
                st.success(f"{len(res.proposal_ids)} suggestion(s) are waiting for your approval in the Approvals tab.")
            with st.expander("Tools used (audit trail)"):
                st.json([{k: v for k, v in t.items() if k != "at"} for t in res.trace])
        except Exception as exc:
            st.error(str(exc))
with tab2:
    with ui.db() as conn:
        pending = agents.list_proposals(conn, user, "pending")
    if pending.empty:
        ui.empty_state("No suggestions are waiting for approval.", "✅")
    for r in pending.itertuples():
        st.markdown(f"<div class='card'><b>{ui.esc(r.full_name)}</b> ({ui.esc(r.student_id)}) · {ui.esc(agents.framework.PROPOSAL_TYPES.get(r.proposal_type, r.proposal_type))}"
                    f"<br>{ui.esc(r.description)}</div>", unsafe_allow_html=True)
        note = st.text_input("Note (optional)", key=f"note_{r.proposal_id}", max_chars=200)
        a, b = st.columns(2)
        if a.button("Approve (record my decision)", key=f"ap_{r.proposal_id}"):
            with ui.db() as conn:
                agents.decide_proposal(conn, user, int(r.proposal_id), True, note)
            st.rerun()
        if b.button("Reject", key=f"rj_{r.proposal_id}"):
            with ui.db() as conn:
                agents.decide_proposal(conn, user, int(r.proposal_id), False, note)
            st.rerun()
    st.caption("Approving only records your decision. Any follow-up with the student is done by you, outside the system.")
    with ui.db() as conn:
        decided = agents.list_proposals(conn, user, None)
    ui.show_df(decided[decided["status"] != "pending"][["proposal_id", "student_id", "full_name", "proposal_type", "status", "decided_at", "decision_note"]], height=240)
with tab3:
    with ui.db() as conn:
        hist = agents.run_history(conn, user)
    ui.show_df(hist.drop(columns=["tools_json"]), height=320)
