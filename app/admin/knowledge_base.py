"""Admin: knowledge base for the AI assistants (RAG) - documents, search test, rebuild."""
from __future__ import annotations

import streamlit as st

from app import auth, ui
from src.rag import retriever, store

user = auth.require_role("admin")
ui.header("Knowledge base (RAG)", "Reference material the AI assistants retrieve and cite when answering")
st.info("How it works: when someone asks a question, the assistant first retrieves the most relevant passages from this knowledge base (TF-IDF search, fully offline) "
        "and answers from them, citing the sources. Only non-personal reference material belongs here - never student records.")
tabs = st.tabs(["Documents", "Add document", "Test retrieval"])
with tabs[0]:
    with ui.db() as conn:
        docs = store.list_documents(conn, user)
    ui.metric_row([("Documents", len(docs), f"{int(docs['active'].sum())} active"), ("Chunks indexed", int(docs["chunks"].sum()), "searchable passages"),
                   ("Custom documents", int((docs["source_type"] == "custom").sum()), "added by administrators")])
    st.write("")
    kind = st.selectbox("Show", ["all"] + sorted(docs["source_type"].unique().tolist()))
    ui.show_df(docs if kind == "all" else docs[docs["source_type"] == kind], height=320)
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Rebuild built-in documents", help="Regenerates curriculum, rules, study topics and help from the current database and docs. Custom documents are kept."):
            with ui.db() as conn:
                n = store.rebuild(conn, user)
            st.success(f"Rebuilt {n} built-in documents.")
            st.rerun()
    with c2:
        pick = st.selectbox("Activate / deactivate a document", docs["doc_id"].tolist(), format_func=lambda i: f"#{i} · {docs.set_index('doc_id').loc[i, 'title'][:60]}")
        active = bool(docs.set_index("doc_id").loc[pick, "active"])
        if st.button("Deactivate" if active else "Activate"):
            with ui.db() as conn:
                store.set_document_active(conn, user, int(pick), not active)
            st.rerun()
with tabs[1]:
    title = st.text_input("Title", max_chars=120)
    audience = st.radio("Who can retrieve it?", ["all", "staff"], horizontal=True, format_func=lambda a: "Everyone (students too)" if a == "all" else "Teachers and admins only")
    upload = st.file_uploader("Upload a .txt or .md file (optional)", type=["txt", "md"])
    text = st.text_area("...or paste the text", height=200, max_chars=store.MAX_DOC_CHARS)
    if st.button("Add to knowledge base", type="primary"):
        content = upload.getvalue().decode("utf-8", errors="ignore") if upload is not None else text
        try:
            with ui.db() as conn:
                store.add_document(conn, user, title, content, audience)
            st.success("Added. It is searchable immediately.")
        except store.KnowledgeError as exc:
            st.error(str(exc))
with tabs[2]:
    q = st.text_input("Ask a test question", placeholder="e.g. What are the credits for Machine Learning?", max_chars=300)
    role = st.radio("Search as", ["student", "teacher"], horizontal=True)
    if q:
        with ui.db() as conn:
            found = retriever.retrieve(conn, role, q, k=5)
        if not found:
            ui.empty_state("No relevant passage found (the assistant would say it has no reference for this).")
        for i, p in enumerate(found, 1):
            st.markdown(f"**[{i}] {ui.esc(p.title)}** · {ui.esc(p.source_type)} · score {p.score:.2f}")
            st.caption(p.text)
