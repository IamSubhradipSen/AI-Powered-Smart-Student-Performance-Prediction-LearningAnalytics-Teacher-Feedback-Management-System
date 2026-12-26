"""CSV / Excel / PDF exports. Builders go through the authorised services, and every export is audit-logged."""
from __future__ import annotations

import io
import re
import sqlite3
from datetime import datetime
from typing import Any

import pandas as pd

from src.authentication.access import AccessDeniedError
from src.authentication.service import AuthUser
from src.database.audit import record_audit


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")  # BOM so Excel opens UTF-8 correctly


def to_xlsx_bytes(sheets: dict[str, pd.DataFrame]) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for name, df in sheets.items():
            safe = re.sub(r"[\\/*?:\[\]]", "-", name)[:31] or "Sheet"
            (df if not df.empty else pd.DataFrame({"info": ["No data"]})).to_excel(writer, sheet_name=safe, index=False)
    return buf.getvalue()


def _md_inline(text: str) -> str:
    text = re.sub(r"&", "&amp;", text)
    text = re.sub(r"<", "&lt;", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", text)
    return text


def to_pdf_bytes(title: str, markdown_text: str, tables: dict[str, pd.DataFrame] | None = None) -> bytes:
    """Render simple Markdown (#, ##, ###, bullets, bold/italic) and tables into a PDF with reportlab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=10, leading=14)
    h1, h2, h3 = styles["Title"], styles["Heading2"], styles["Heading3"]
    buf = io.BytesIO()
    wide = any(len(df.columns) > 6 for df in (tables or {}).values())
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4) if wide else A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.5 * cm,
                            bottomMargin=1.5 * cm, title=title)
    flow: list[Any] = [Paragraph(_md_inline(title), h1), Paragraph(f"Generated {datetime.now():%Y-%m-%d %H:%M}", styles["Italic"]), Spacer(1, 10)]
    for raw in markdown_text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            flow.append(Spacer(1, 4))
        elif line.startswith("# "):
            continue  # title already shown
        elif line.startswith("## "):
            flow.append(Paragraph(_md_inline(line[3:]), h2))
        elif line.startswith("### "):
            flow.append(Paragraph(_md_inline(line[4:]), h3))
        elif re.match(r"^\s*[-*] ", line):
            flow.append(Paragraph("&bull; " + _md_inline(re.sub(r"^\s*[-*] ", "", line)), ParagraphStyle("b", parent=body, leftIndent=14)))
        else:
            flow.append(Paragraph(_md_inline(line), body))
    for name, df in (tables or {}).items():
        if df is None or df.empty:
            continue
        flow += [Spacer(1, 12), Paragraph(_md_inline(name), h3)]
        small = ParagraphStyle("cell", parent=body, fontSize=7.5, leading=9)
        data = [[Paragraph(str(c), small) for c in df.columns]] + [[Paragraph("" if pd.isna(v) else (f"{v:.2f}" if isinstance(v, float) else str(v)), small) for v in row]
                                                                  for row in df.head(60).itertuples(index=False)]
        t = Table(data, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF9")), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        flow.append(t)
        if len(df) > 60:
            flow.append(Paragraph(f"(first 60 of {len(df)} rows shown)", styles["Italic"]))
    doc.build(flow)
    return buf.getvalue()


def log_export(conn: sqlite3.Connection, user: AuthUser, what: str, fmt: str) -> None:
    record_audit(conn, user.user_id, "data_exported", "export", what, {"format": fmt})
    conn.commit()


def student_report(conn: sqlite3.Connection, user: AuthUser, student_id: str, semester_id: int | None = None) -> tuple[str, dict[str, pd.DataFrame]]:
    """Markdown + tables for one student (access-checked through the agent tools)."""
    from src.agents import run_agent
    res = run_agent(conn, user, "report_generation", scope="student", student_id=student_id, semester_id=semester_id)
    from src.services import academics
    extra = {"Semester results": academics.semester_results(conn, user, student_id),
             "Attendance": academics.attendance(conn, user, student_id, semester_id)}
    return res.summary, {**res.tables, **extra}


def class_report(conn: sqlite3.Connection, user: AuthUser, section: str | None, semester_id: int | None) -> tuple[str, dict[str, pd.DataFrame]]:
    from src.agents import run_agent
    if user.role not in ("teacher", "admin"):
        raise AccessDeniedError("Staff only.")
    res = run_agent(conn, user, "report_generation", scope="class", section=section, semester_id=semester_id)
    return res.summary, res.tables
