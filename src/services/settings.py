"""Configurable rules stored in the database: thresholds, grade scale, risk definitions."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from src.database.audit import record_audit, utc_now_iso


@dataclass(frozen=True)
class GradeRule:
    grade: str
    min_marks: float
    grade_point: float
    is_pass: bool


def get_setting(conn: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    return row[0] if row else default


def get_float(conn: sqlite3.Connection, key: str, default: float) -> float:
    try:
        return float(get_setting(conn, key, str(default)))
    except (TypeError, ValueError):
        return default


def set_setting(conn: sqlite3.Connection, key: str, value: str, actor_user_id: str | None = None) -> None:
    if conn.execute("SELECT 1 FROM app_settings WHERE key = ?", (key,)).fetchone() is None:
        raise KeyError(f"Unknown setting: {key}")
    conn.execute("UPDATE app_settings SET value = ?, updated_at = ? WHERE key = ?", (str(value), utc_now_iso(), key))
    record_audit(conn, actor_user_id, "setting_changed", "app_settings", key, {"value": str(value)})


def all_settings(conn: sqlite3.Connection) -> list[tuple[str, str, str]]:
    return [(r[0], r[1], r[2] or "") for r in conn.execute("SELECT key, value, description FROM app_settings ORDER BY key")]


def risk_thresholds(conn: sqlite3.Connection) -> tuple[float, float]:
    return get_float(conn, "risk_high_sgpa_below", 6.0), get_float(conn, "risk_moderate_sgpa_below", 7.0)


def attendance_thresholds(conn: sqlite3.Connection) -> tuple[float, float]:
    """(warning %, critical %)."""
    return get_float(conn, "attendance_warning_pct", 75.0), get_float(conn, "attendance_critical_pct", 65.0)


def risk_category(sgpa: float, high_below: float = 6.0, moderate_below: float = 7.0) -> str:
    """Documented, configurable risk definition based on SGPA."""
    if sgpa < high_below:
        return "High"
    if sgpa < moderate_below:
        return "Moderate"
    return "Low"


def load_grade_scale(conn: sqlite3.Connection) -> list[GradeRule]:
    rows = conn.execute("SELECT grade, min_marks, grade_point, is_pass FROM grade_scale ORDER BY min_marks DESC").fetchall()
    return [GradeRule(r[0], float(r[1]), float(r[2]), bool(r[3])) for r in rows]


def grade_for(total: float, scale: list[GradeRule]) -> GradeRule:
    for rule in scale:  # scale sorted by min_marks descending
        if total >= rule.min_marks:
            return rule
    return scale[-1]


def validate_grade_scale(rows: list[tuple[str, float, float, int]]) -> list[str]:
    """Return problems with a proposed grade scale (empty list = valid)."""
    problems: list[str] = []
    if not rows:
        return ["Grade scale cannot be empty."]
    names = [r[0] for r in rows]
    if len(set(names)) != len(names) or any(not n.strip() for n in names):
        problems.append("Grade names must be unique and non-empty.")
    if min(r[1] for r in rows) != 0:
        problems.append("The lowest grade must start at 0 marks.")
    mins = [r[1] for r in rows]
    if len(set(mins)) != len(mins):
        problems.append("Two grades share the same minimum marks.")
    ordered = sorted(rows, key=lambda r: r[1], reverse=True)
    gps = [r[2] for r in ordered]
    if gps != sorted(gps, reverse=True):
        problems.append("Higher marks must not give a lower grade point.")
    if any(not (0 <= r[1] <= 100) for r in rows):
        problems.append("Minimum marks must be between 0 and 100.")
    if any(r[2] < 0 for r in rows):
        problems.append("Grade points cannot be negative.")
    return problems


def save_grade_scale(conn: sqlite3.Connection, rows: list[tuple[str, float, float, int]], actor_user_id: str | None) -> None:
    problems = validate_grade_scale(rows)
    if problems:
        raise ValueError(" ".join(problems))
    conn.execute("DELETE FROM grade_scale")
    conn.executemany("INSERT INTO grade_scale(grade, min_marks, grade_point, is_pass) VALUES (?,?,?,?)", rows)
    record_audit(conn, actor_user_id, "grade_scale_changed", "grade_scale", None, {"grades": [r[0] for r in rows]})
