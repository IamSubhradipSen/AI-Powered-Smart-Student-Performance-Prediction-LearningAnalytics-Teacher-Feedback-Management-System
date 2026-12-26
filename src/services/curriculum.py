"""Curriculum structure: category credit limits (minimum required / maximum), the 8-semester plan, student credit progress."""
from __future__ import annotations

import sqlite3

import pandas as pd

from src.authentication import access
from src.authentication.service import AuthUser


def category_summary(conn: sqlite3.Connection) -> pd.DataFrame:
    """Required (minimum) and maximum credits per category vs what the semester plan contains."""
    df = pd.read_sql_query(
        "SELECT c.category, c.description, c.graded, c.credits_required AS required, c.max_credits AS maximum, "
        "COALESCE((SELECT SUM(credits) FROM subjects s WHERE s.category=c.category), 0) AS planned, "
        "COALESCE((SELECT SUM(credits) FROM curriculum_courses k WHERE k.category=c.category), 0) AS catalogue "
        "FROM curriculum_categories c ORDER BY c.display_order", conn)
    # non-graded requirements are tracked as requirements only (no marks), so 'planned' = required for them
    df.loc[df["graded"] == 0, "planned"] = df.loc[df["graded"] == 0, "required"]
    df["status"] = df.apply(lambda r: "OK" if r["required"] <= r["planned"] <= r["maximum"] else "CHECK", axis=1)
    return df


def validate_plan(conn: sqlite3.Connection) -> list[str]:
    """Problems with the curriculum plan (empty list = every category within its min/max credit limits)."""
    problems = []
    for r in category_summary(conn).itertuples():
        if r.planned < r.required:
            problems.append(f"{r.category}: planned {r.planned:g} credits is below the required {r.required:g}.")
        if r.planned > r.maximum:
            problems.append(f"{r.category}: planned {r.planned:g} credits exceeds the maximum {r.maximum:g}.")
    return problems


def semester_plan(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query(
        "SELECT s.semester_id AS semester, COUNT(*) AS courses, SUM(s.credits) AS credits, "
        "SUM(CASE WHEN s.category='FC' THEN s.credits ELSE 0 END) AS FC, SUM(CASE WHEN s.category='DLES' THEN s.credits ELSE 0 END) AS DLES, "
        "SUM(CASE WHEN s.category='DC' THEN s.credits ELSE 0 END) AS DC, SUM(CASE WHEN s.category='SPE' THEN s.credits ELSE 0 END) AS SPE, "
        "SUM(CASE WHEN s.category='PI' THEN s.credits ELSE 0 END) AS PI, SUM(CASE WHEN s.category='OE' THEN s.credits ELSE 0 END) AS OE "
        "FROM subjects s GROUP BY s.semester_id ORDER BY s.semester_id", conn)


def catalogue(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT course_code, title, category, course_type, ltpj, credits, semester_id, status FROM curriculum_courses "
                             "ORDER BY category, course_code", conn)


def student_credit_progress(conn: sqlite3.Connection, user: AuthUser, student_id: str) -> pd.DataFrame:
    """Per category: required, registered (all enrolled), earned (passed) credits for one student."""
    access.require_student_access(conn, user, student_id)
    df = pd.read_sql_query(
        "SELECT c.category, c.description, c.credits_required AS required, c.max_credits AS maximum, c.graded, "
        "COALESCE(SUM(CASE WHEN r.student_id IS NOT NULL THEN s.credits END), 0) AS attempted, "
        "COALESCE(SUM(CASE WHEN r.grade IS NOT NULL AND r.grade <> 'F' THEN s.credits END), 0) AS earned "
        "FROM curriculum_categories c LEFT JOIN subjects s ON s.category=c.category "
        "LEFT JOIN subject_results r ON r.subject_id=s.subject_id AND r.student_id=? GROUP BY c.category ORDER BY c.display_order",
        conn, params=[student_id])
    df["remaining"] = (df["required"] - df["earned"]).clip(lower=0)
    return df
