"""Student: AI study assistant (real LLM if an API key is configured, built-in demo mode otherwise)."""
from __future__ import annotations

import streamlit as st

from app import auth, components, ui
from src.llm import assistant
from src.llm.provider import DemoProvider, get_provider

user = auth.require_role("student")
ui.header("AI study assistant", "Ask about your results, curriculum and rules (answers cite the knowledge base), weak subjects, revision plans or tricky topics")
provider = get_provider()
if isinstance(provider, DemoProvider):
    st.info("Demo mode: answers come from the built-in assistant, which uses your own academic data. Add an API key in the `.env` file to use a full AI model.")
else:
    st.success(f"Connected to the {provider.name} AI service. Only anonymised academic summaries are sent - never your name, email or ID.")
ui.ensure_ml()

if "chat_student" not in st.session_state:
    st.session_state.chat_student = []
prompts = ["Explain my results", "Which subjects should I focus on?", "Make a revision plan", "How is my attendance?", "How many credits do I still need?", "Which courses are in semester 5?"]
cols = st.columns(3)
clicked = None
for i, p in enumerate(prompts):
    if cols[i % 3].button(p, key=f"qp_{i}", width="stretch"):
        clicked = p
for m in st.session_state.chat_student:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        components.render_sources(m.get("sources", []))
typed = st.chat_input("Ask a question (max 1000 characters)")
question = clicked or typed
if question:
    st.session_state.chat_student.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    sources: list = []
    try:
        with st.spinner("Thinking..."):
            with ui.db() as conn:
                reply = assistant.ask_student(conn, user, question, history=st.session_state.chat_student[:-1], provider=provider)
        text, sources = reply.text, reply.sources
        if reply.notice:
            st.warning(reply.notice)
    except ValueError as exc:
        text = str(exc)
    except Exception:
        text = "Sorry, something went wrong. Please try again."
    st.session_state.chat_student.append({"role": "assistant", "content": text, "sources": sources})
    with st.chat_message("assistant"):
        st.markdown(text)
        components.render_sources(sources)
if st.session_state.chat_student and st.button("Clear conversation"):
    st.session_state.chat_student = []
    st.rerun()
