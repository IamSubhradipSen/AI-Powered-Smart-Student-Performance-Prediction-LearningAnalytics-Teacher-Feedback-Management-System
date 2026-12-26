"""Retrieval for RAG: TF-IDF (word + bigram) cosine similarity over knowledge-base chunks.

Fully offline (scikit-learn only). Retrieval respects the audience of each document: students never retrieve staff-only material.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

MIN_SCORE = 0.12
_CACHE: dict[tuple, tuple] = {}
_TOKEN = re.compile(r"[a-z0-9]+")


def _stem(tok: str) -> str:
    """Crude stemmer for lexical matching: words are cut to 6 letters ('electives' = 'elective', 'calculated' = 'calculation');
    tokens containing digits (course codes such as BCSE209L, semester numbers) are kept whole."""
    return tok if any(ch.isdigit() for ch in tok) else tok[:6]


def analyzer(text: str) -> list[str]:
    toks = [_stem(t) for t in _TOKEN.findall(text.lower()) if t not in ENGLISH_STOP_WORDS and (len(t) > 1 or t.isdigit())]
    return toks + [f"{a} {b}" for a, b in zip(toks, toks[1:])]


@dataclass(frozen=True)
class Passage:
    doc_id: int
    title: str
    source_type: str
    text: str
    score: float


def _signature(conn: sqlite3.Connection, audiences: tuple[str, ...]) -> tuple:
    row = conn.execute("SELECT COUNT(*), COALESCE(MAX(doc_id),0), COALESCE(SUM(active),0), COALESCE(MAX(created_at),'') FROM kb_documents").fetchone()
    path = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    chunks = conn.execute("SELECT COUNT(*), COALESCE(MAX(chunk_id),0) FROM kb_chunks").fetchone()
    return (path, tuple(row), tuple(chunks), audiences)


def _build(conn: sqlite3.Connection, audiences: tuple[str, ...]):
    marks = ",".join("?" for _ in audiences)
    rows = conn.execute(f"SELECT c.chunk_id, d.doc_id, d.title, d.source_type, c.text FROM kb_chunks c JOIN kb_documents d USING(doc_id) "
                        f"WHERE d.active=1 AND d.audience IN ({marks}) ORDER BY c.chunk_id", audiences).fetchall()
    if not rows:
        return None
    docs = [f"{r['title']}. {r['title']}. {r['text']}" for r in rows]      # title counted twice: titles are strong signals
    vec = TfidfVectorizer(analyzer=analyzer, sublinear_tf=True)
    matrix = vec.fit_transform(docs)
    title_matrix = vec.transform([r["title"] for r in rows])      # separate title match gives an extra boost
    return vec, (matrix, title_matrix), [(r["doc_id"], r["title"], r["source_type"], r["text"]) for r in rows]


def retrieve(conn: sqlite3.Connection, role: str, query: str, k: int = 3, min_score: float = MIN_SCORE) -> list[Passage]:
    """Top-k relevant passages for ``query`` visible to ``role`` (at most two chunks per document)."""
    query = (query or "").strip()[:1000]
    if not query:
        return []
    audiences = ("all",) if role == "student" else ("all", "staff")
    try:
        sig = _signature(conn, audiences)
    except sqlite3.OperationalError:  # knowledge-base tables not created yet
        return []
    if sig not in _CACHE:
        _CACHE.clear()
        built = _build(conn, audiences)
        _CACHE[sig] = built  # type: ignore[assignment]
    built = _CACHE[sig]
    if not built:
        return []
    vec, (matrix, title_matrix), meta = built  # type: ignore[misc]
    q = vec.transform([query])
    if q.nnz == 0:
        return []
    scores = (matrix @ q.T).toarray().ravel() + 0.6 * (title_matrix @ q.T).toarray().ravel()
    out: list[Passage] = []
    per_doc: dict[int, int] = {}
    for i in np.argsort(-scores):
        if scores[i] < min_score or len(out) >= k:
            break
        doc_id, title, source, text = meta[i]
        if per_doc.get(doc_id, 0) >= 2:
            continue
        per_doc[doc_id] = per_doc.get(doc_id, 0) + 1
        out.append(Passage(doc_id, title, source, text, float(scores[i])))
    return out
