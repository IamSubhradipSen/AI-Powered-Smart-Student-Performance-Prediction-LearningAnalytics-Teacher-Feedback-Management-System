"""Knowledge-base storage: documents, chunks, and the (admin-only) management operations."""
from __future__ import annotations

import re
import sqlite3

import pandas as pd

from src.authentication.access import AccessDeniedError
from src.authentication.service import AuthUser
from src.database.audit import record_audit, utc_now_iso

BUILTIN_SOURCES = ("curriculum", "policy", "study", "help")
MAX_DOC_CHARS = 60_000
CHUNK_CHARS = 700


class KnowledgeError(ValueError):
    pass


def ensure_tables(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS kb_documents(doc_id INTEGER PRIMARY KEY, title TEXT NOT NULL, source_type TEXT NOT NULL, "
                 "audience TEXT NOT NULL DEFAULT 'all', content TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, created_by TEXT, created_at TEXT NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS kb_chunks(chunk_id INTEGER PRIMARY KEY, doc_id INTEGER NOT NULL REFERENCES kb_documents(doc_id) ON DELETE CASCADE, "
                 "chunk_index INTEGER NOT NULL, text TEXT NOT NULL)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_kb_chunks_doc ON kb_chunks(doc_id)")


def chunk_text(text: str, size: int = CHUNK_CHARS) -> list[str]:
    """Split on paragraph/sentence boundaries into chunks of roughly ``size`` characters."""
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        pieces = [p] if len(p) <= size else re.split(r"(?<=[.!?])\s+", p)
        for piece in pieces:
            if cur and len(cur) + len(piece) + 1 > size:
                chunks.append(cur)
                cur = ""
            cur = f"{cur} {piece}".strip()
    if cur:
        chunks.append(cur)
    return chunks or [text.strip()]


def _insert(conn: sqlite3.Connection, title: str, source_type: str, audience: str, content: str, created_by: str | None) -> int:
    cur = conn.execute("INSERT INTO kb_documents(title, source_type, audience, content, active, created_by, created_at) VALUES (?,?,?,?,1,?,?)",
                       (title, source_type, audience, content, created_by, utc_now_iso()))
    conn.executemany("INSERT INTO kb_chunks(doc_id, chunk_index, text) VALUES (?,?,?)", [(cur.lastrowid, i, c) for i, c in enumerate(chunk_text(content))])
    return int(cur.lastrowid)


def rebuild_builtin(conn: sqlite3.Connection, actor: str | None = None) -> int:
    """(Re)generate the built-in documents from the current database rules and curriculum. Custom documents are kept."""
    from src.rag import builtin
    ensure_tables(conn)
    marks = ",".join("?" for _ in BUILTIN_SOURCES)
    conn.execute(f"DELETE FROM kb_chunks WHERE doc_id IN (SELECT doc_id FROM kb_documents WHERE source_type IN ({marks}))", BUILTIN_SOURCES)
    conn.execute(f"DELETE FROM kb_documents WHERE source_type IN ({marks})", BUILTIN_SOURCES)
    n = 0
    for title, source, audience, content in builtin.all_builtin(conn):
        _insert(conn, title, source, audience, content, actor)
        n += 1
    record_audit(conn, actor, "knowledge_base_rebuilt", "kb_documents", None, {"documents": n})
    return n


def _admin(user: AuthUser) -> None:
    if user.role != "admin":
        raise AccessDeniedError("Administrators only.")


def add_document(conn: sqlite3.Connection, user: AuthUser, title: str, content: str, audience: str = "all") -> int:
    """Add reference material (study notes, syllabus text, policies). Must not contain personal student data."""
    _admin(user)
    title, content = (title or "").strip(), (content or "").replace("\x00", "").strip()
    if not (3 <= len(title) <= 120):
        raise KnowledgeError("Title must be 3-120 characters.")
    if len(content) < 40:
        raise KnowledgeError("The document is too short to be useful (minimum 40 characters).")
    if len(content) > MAX_DOC_CHARS:
        raise KnowledgeError(f"The document is too long (maximum {MAX_DOC_CHARS:,} characters).")
    if audience not in ("all", "staff"):
        raise KnowledgeError("Audience must be 'all' or 'staff'.")
    doc_id = _insert(conn, title, "custom", audience, content, user.user_id)
    record_audit(conn, user.user_id, "knowledge_document_added", "kb_documents", str(doc_id), {"audience": audience, "chars": len(content)})
    conn.commit()
    return doc_id


def set_document_active(conn: sqlite3.Connection, user: AuthUser, doc_id: int, active: bool) -> None:
    _admin(user)
    if conn.execute("SELECT 1 FROM kb_documents WHERE doc_id=?", (doc_id,)).fetchone() is None:
        raise KnowledgeError("Unknown document.")
    conn.execute("UPDATE kb_documents SET active=? WHERE doc_id=?", (int(active), doc_id))
    record_audit(conn, user.user_id, "knowledge_document_activated" if active else "knowledge_document_deactivated", "kb_documents", str(doc_id))
    conn.commit()


def rebuild(conn: sqlite3.Connection, user: AuthUser) -> int:
    _admin(user)
    n = rebuild_builtin(conn, user.user_id)
    conn.commit()
    return n


def list_documents(conn: sqlite3.Connection, user: AuthUser) -> pd.DataFrame:
    _admin(user)
    return pd.read_sql_query("SELECT d.doc_id, d.title, d.source_type, d.audience, d.active, COUNT(c.chunk_id) AS chunks, d.created_at FROM kb_documents d "
                             "LEFT JOIN kb_chunks c USING(doc_id) GROUP BY d.doc_id ORDER BY d.source_type, d.doc_id", conn)
