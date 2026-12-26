"""Teacher: AI teaching assistant (class summaries, analytics explanations, drafts)."""
from __future__ import annotations

import streamlit as st

from app import auth, components, ui
from src.llm import assistant
from src.llm.provider import DemoProvider, get_provider
from src.services import academics

user = auth.require_role("teacher")
ui.header("AI teaching assistant", "Summarise class performance, explain analytics and draft reports")
provider = get_provider()
if isinstance(provider, DemoProvider):
    st.info("Demo mode: answers come from the built-in assistant using aggregated class statistics. Add an API key in `.env` to use a full AI model.")
else:
    st.success(f"Connected to the {provider.name} AI service. Only aggregated, anonymised class statistics are sent.")
ui.ensure_ml()
c1, c2 = st.columns(2)
section = c1.selectbox("Section", components.section_options(user))
with ui.db() as conn:
    sems = academics.cohort_semester_results(conn, user, section)["semester_id"].unique().tolist()
sem = c2.selectbox("Semester", sorted(sems), index=max(len(sems) - 1, 0), format_func=lambda s: f"Semester {s}") if sems else None
if "chat_teacher" not in st.session_state:
    st.session_state.chat_teacher = []
prompts = ["Summarise the class performance", "Which subjects need additional attention?", "Explain the grade distribution", "Draft a class performance report", "How should I use the risk predictions?"]
cols = st.columns(len(prompts))
clicked = None
for i, p in enumerate(prompts):
    if cols[i].button(p, key=f"tq_{i}", width="stretch"):
        clicked = p
for m in st.session_state.chat_teacher:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        components.render_sources(m.get("sources", []))
question = clicked or st.chat_input("Ask about your class (max 1000 characters)")
if question:
    st.session_state.chat_teacher.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    sources: list = []
    try:
        with st.spinner("Thinking..."):
            with ui.db() as conn:
                reply = assistant.ask_teacher(conn, user, question, section, int(sem) if sem else None, st.session_state.chat_teacher[:-1], provider)
        text, sources = reply.text, reply.sources
        if reply.notice:
            st.warning(reply.notice)
    except ValueError as exc:
        text = str(exc)
    except Exception:
        text = "Sorry, something went wrong. Please try again."
    st.session_state.chat_teacher.append({"role": "assistant", "content": text, "sources": sources})
    with st.chat_message("assistant"):
        st.markdown(text)
        components.render_sources(sources)
