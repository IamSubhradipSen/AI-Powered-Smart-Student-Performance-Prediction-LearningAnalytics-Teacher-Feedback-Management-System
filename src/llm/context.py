"""Builds minimal, privacy-preserving context for the AI assistant.

No names, emails, roll numbers or student IDs are ever included, and free-text feedback comments are excluded.
Only the facts the signed-in user is authorised to see are collected (each call goes through access control).
"""
from __future__ import annotations

import sqlite3
from typing import Any

import pandas as pd

from src.authentication.service import AuthUser
from src.ml import predict as P
from src.recommendations import study_plan
from src.services import academics, curriculum
from src.services import settings as cfg


def student_context(conn: sqlite3.Connection, user: AuthUser, student_id: str, semester_id: int | None = None) -> dict[str, Any]:
    prof = academics.student_profile(conn, user, student_id)
    sem = semester_id or prof["latest_result_semester"]
    res = academics.subject_results(conn, user, student_id, sem)
    att = academics.attendance(conn, user, student_id, sem)[["subject_id", "attendance_pct"]]
    subs = res.merge(att, on="subject_id", how="left")
    subjects = [{"code": r.subject_code, "name": r.subject_name, "total": float(r.total_marks), "grade": r.grade,
                 "internal_pct": round(float(r.internal_total) / 60 * 100, 1),
                 "attendance_pct": None if pd.isna(r.attendance_pct) else float(r.attendance_pct)} for r in subs.itertuples()]
    sems = academics.semester_results(conn, user, student_id)
    fb = academics.feedback(conn, user, student_id)
    weak = study_plan.weak_subjects(conn, user, student_id, sem)
    ctx: dict[str, Any] = {
        "semester": int(sem) if sem else None, "cgpa": prof["cgpa"], "latest_sgpa": prof["latest_sgpa"], "risk_status": prof["risk_status"],
        "attendance_pct": prof["latest_attendance_pct"], "subjects": subjects,
        "sgpa_history": [{"semester": int(r.semester_id), "sgpa": float(r.sgpa)} for r in sems.itertuples()],
        "weak_subjects": [{"name": r.subject_name, "reason": r.reason} for r in weak.itertuples() if r.is_weak or r.weakness > 35][:4],
        "credit_progress": [{"category": r.category, "required": float(r.required), "earned": float(r.earned), "remaining": float(r.remaining)}
                            for r in curriculum.student_credit_progress(conn, user, student_id).itertuples() if r.graded],
        "positive_feedback_count": int(fb["positive_count"].sum()) if not fb.empty else 0,
        "improvement_feedback_count": int(fb["improvement_count"].sum()) if not fb.empty else 0,
        "thresholds": {"attendance_warning": cfg.attendance_thresholds(conn)[0], "weak_below": cfg.get_float(conn, "weak_subject_marks_below", 60.0)},
    }
    try:
        out = P.next_semester_outlook(conn, user, student_id, save=False, explain=False)
        if out.get("available"):
            ctx["forecast"] = {"next_sgpa": out["predicted_next_sgpa"], "risk": out["risk_label"]}
    except Exception:  # forecasts are optional context
        pass
    return ctx


def class_context(conn: sqlite3.Connection, user: AuthUser, section: str | None = None, semester_id: int | None = None) -> dict[str, Any]:
    df = academics.cohort_subject_results(conn, user, section, semester_id)
    ctx: dict[str, Any] = {"section": section or "All", "semester": semester_id}
    if df.empty:
        return {**ctx, "students": 0, "subjects": []}
    sem = semester_id or int(df["semester_id"].max())
    df = df[df["semester_id"] == sem]
    ctx["semester"] = sem
    ctx["students"] = int(df["student_id"].nunique())
    warn = cfg.attendance_thresholds(conn)[0]
    subjects = []
    for (code, name), g in df.groupby(["subject_code", "subject_name"]):
        subjects.append({"code": code, "name": name, "average": round(float(g["total_marks"].mean()), 1), "highest": float(g["total_marks"].max()),
                         "lowest": float(g["total_marks"].min()), "fail_rate_pct": round(float((g["grade"] == "F").mean() * 100), 1),
                         "low_attendance_pct": round(float((g["attendance_pct"] < warn).mean() * 100), 1)})
    ctx["subjects"] = sorted(subjects, key=lambda s: s["average"])
    ctx["grade_distribution"] = df["grade"].value_counts().to_dict()
    try:
        out = P.cohort_outlook(conn, user, section)
        ctx["predicted_risk_counts"] = out["risk_label"].value_counts().to_dict()
    except Exception:
        ctx["predicted_risk_counts"] = {}
    return ctx
