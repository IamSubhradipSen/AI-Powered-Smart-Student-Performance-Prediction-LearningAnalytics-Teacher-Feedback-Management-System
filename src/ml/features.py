"""Feature engineering. Every feature only uses information available at prediction time:

* marks task  - predicts a subject's final total BEFORE the final exam: uses internal assessments, the
  subject's attendance and information from PREVIOUS semesters only.
* semester task - predicts the NEXT semester's SGPA / risk from history up to the current semester.
"""
from __future__ import annotations

import sqlite3

import numpy as np
import pandas as pd

from src.services import settings as cfg

RISK_ORDER = ["Low", "Moderate", "High"]

SUBJECT_NUMERIC = ["internal_total", "internal_tests", "coursework", "attendance_pct", "sem_attendance_pct", "prior_sgpa",
                   "prior_cgpa", "prior_avg_total", "prior_fail_cum", "prior_neg_fb_cum", "prior_pos_fb_cum", "semester_id", "credits"]
SUBJECT_CATEGORICAL = ["category", "course_type"]
SEMESTER_NUMERIC = ["sgpa", "cgpa", "sgpa_delta", "sgpa_mean3", "sgpa_std", "att_mean", "internal_pct", "fail_cum",
                    "low_att_cnt", "neg_fb_cum", "pos_fb_cum", "semester_id"]
CLUSTER_FEATURES = ["cgpa", "att_mean", "internal_pct", "sgpa_slope", "sgpa_std", "fail_cum", "neg_fb"]

FEATURE_LABELS = {
    "internal_total": "Internal marks (out of 60)", "internal_tests": "Internal tests (out of 30)", "coursework": "Quizzes/assignments (out of 30)",
    "attendance_pct": "Subject attendance %", "sem_attendance_pct": "Semester attendance %", "prior_sgpa": "Previous semester SGPA",
    "prior_cgpa": "CGPA before this semester", "prior_avg_total": "Average marks in earlier semesters", "prior_fail_cum": "Earlier failed subjects",
    "prior_neg_fb_cum": "Earlier improvement-related feedback", "prior_pos_fb_cum": "Earlier positive feedback",
    "semester_id": "Semester number", "credits": "Subject credits", "category": "Course category", "course_type": "Course type",
    "sgpa": "Latest SGPA", "cgpa": "Latest CGPA", "sgpa_delta": "Change in SGPA", "sgpa_mean3": "Average SGPA (last 3 semesters)",
    "sgpa_std": "SGPA variability", "att_mean": "Average attendance %", "internal_pct": "Internal assessment %", "fail_cum": "Failed subjects so far",
    "low_att_cnt": "Subjects with low attendance", "neg_fb_cum": "Improvement-related feedback so far", "pos_fb_cum": "Positive feedback so far",
    "sgpa_slope": "SGPA trend (slope)", "neg_fb": "Improvement-related feedback",
}


def pretty(name: str) -> str:
    return FEATURE_LABELS.get(name, name.replace("_", " ").capitalize())


def _q(conn: sqlite3.Connection, sql: str) -> pd.DataFrame:
    return pd.read_sql_query(sql, conn)


def semester_history(conn: sqlite3.Connection) -> pd.DataFrame:
    """One row per student and semester with results and cumulative history."""
    warn_pct = cfg.attendance_thresholds(conn)[0]
    sem = _q(conn, "SELECT student_id, semester_id, sgpa, cgpa FROM semester_results")
    sr = _q(conn, "SELECT student_id, semester_id, internal_total, total_marks, grade FROM subject_results")
    att = _q(conn, "SELECT a.student_id, s.semester_id, 100.0*a.classes_attended/a.classes_held AS att_pct FROM attendance a "
                   "JOIN subjects s USING(subject_id)")
    fb = _q(conn, "SELECT f.student_id, f.semester_id, k.category, COUNT(*) AS n FROM teacher_feedback f "
                  "JOIN feedback_items i USING(feedback_id) JOIN feedback_keywords k USING(keyword_id) "
                  "WHERE f.status='visible' GROUP BY 1,2,3")
    agg_sr = sr.groupby(["student_id", "semester_id"]).agg(
        internal_pct=("internal_total", lambda s: s.mean() / 60 * 100), total_mean=("total_marks", "mean"),
        fail_cnt=("grade", lambda s: int((s == "F").sum()))).reset_index()
    agg_att = att.groupby(["student_id", "semester_id"]).agg(
        att_mean=("att_pct", "mean"), low_att_cnt=("att_pct", lambda s: int((s < warn_pct).sum()))).reset_index()
    if fb.empty:
        fbw = pd.DataFrame(columns=["student_id", "semester_id", "neg_fb", "pos_fb"])
    else:
        fbw = fb.pivot_table(index=["student_id", "semester_id"], columns="category", values="n", aggfunc="sum", fill_value=0).reset_index()
    for col, src in (("neg_fb", "observation"), ("pos_fb", "positive")):
        fbw[col] = fbw[src] if src in fbw.columns else 0
    fbw = fbw[["student_id", "semester_id", "neg_fb", "pos_fb"]]
    h = sem.merge(agg_sr, on=["student_id", "semester_id"], how="left").merge(agg_att, on=["student_id", "semester_id"], how="left") \
           .merge(fbw, on=["student_id", "semester_id"], how="left")
    h[["neg_fb", "pos_fb"]] = h[["neg_fb", "pos_fb"]].fillna(0)
    h = h.sort_values(["student_id", "semester_id"]).reset_index(drop=True)
    g = h.groupby("student_id")
    h["fail_cum"] = g["fail_cnt"].cumsum()
    h["neg_fb_cum"] = g["neg_fb"].cumsum()
    h["pos_fb_cum"] = g["pos_fb"].cumsum()
    h["sgpa_delta"] = g["sgpa"].diff()
    h["sgpa_mean3"] = g["sgpa"].transform(lambda s: s.rolling(3, min_periods=1).mean())
    h["sgpa_std"] = g["sgpa"].transform(lambda s: s.expanding(min_periods=2).std())
    h["total_mean_cum"] = g["total_mean"].transform(lambda s: s.expanding().mean())
    return h


def subject_dataset(conn: sqlite3.Connection) -> pd.DataFrame:
    """One row per student-subject with pre-final-exam features and the final total as target."""
    sr = _q(conn, "SELECT r.student_id, r.subject_id, r.semester_id, r.internal_total, r.total_marks, r.grade_point, "
                  "s.subject_code, s.subject_name, s.credits, s.category, s.course_type FROM subject_results r JOIN subjects s USING(subject_id)")
    comp = _q(conn, "SELECT a.student_id, c.subject_id, c.component_type, SUM(a.marks_obtained) AS m FROM assessment_scores a "
                    "JOIN assessment_components c USING(component_id) GROUP BY 1,2,3")
    cw = comp.pivot_table(index=["student_id", "subject_id"], columns="component_type", values="m", aggfunc="sum").reset_index()
    cw["internal_tests"] = cw.get("internal_test", 0)
    cw["coursework"] = cw[[c for c in cw.columns if c not in ("student_id", "subject_id", "internal_test", "internal_tests")]].sum(axis=1)
    cw = cw[["student_id", "subject_id", "internal_tests", "coursework"]]
    att = _q(conn, "SELECT a.student_id, a.subject_id, 100.0*a.classes_attended/a.classes_held AS attendance_pct FROM attendance a")
    h = semester_history(conn)
    prev = h.copy()
    prev["semester_id"] = prev["semester_id"] + 1  # values of semester k become "prior" for semester k+1
    prev = prev.rename(columns={"sgpa": "prior_sgpa", "cgpa": "prior_cgpa", "total_mean_cum": "prior_avg_total", "fail_cum": "prior_fail_cum",
                                "neg_fb_cum": "prior_neg_fb_cum", "pos_fb_cum": "prior_pos_fb_cum"})
    prev = prev[["student_id", "semester_id", "prior_sgpa", "prior_cgpa", "prior_avg_total", "prior_fail_cum",
                 "prior_neg_fb_cum", "prior_pos_fb_cum"]]
    cur = h[["student_id", "semester_id", "att_mean"]].rename(columns={"att_mean": "sem_attendance_pct"})
    df = sr.merge(cw, on=["student_id", "subject_id"], how="left").merge(att, on=["student_id", "subject_id"], how="left") \
           .merge(cur, on=["student_id", "semester_id"], how="left").merge(prev, on=["student_id", "semester_id"], how="left")
    return df.sort_values(["student_id", "semester_id", "subject_code"]).reset_index(drop=True)


def semester_dataset(conn: sqlite3.Connection, include_unlabelled: bool = False) -> pd.DataFrame:
    """Rows = (student, semester k). Targets describe semester k+1 (NaN for the last semester)."""
    h = semester_history(conn)
    hi, mo = cfg.risk_thresholds(conn)
    h["next_sgpa"] = h.groupby("student_id")["sgpa"].shift(-1)
    h["next_risk"] = h["next_sgpa"].map(lambda v: np.nan if pd.isna(v) else cfg.risk_category(float(v), hi, mo))
    h["sgpa_std"] = h["sgpa_std"]
    return h if include_unlabelled else h.dropna(subset=["next_sgpa"]).reset_index(drop=True)


def student_profiles(conn: sqlite3.Connection) -> pd.DataFrame:
    """One row per student for clustering (all semesters summarised)."""
    h = semester_history(conn)
    rows = []
    for sid, g in h.groupby("student_id"):
        g = g.sort_values("semester_id")
        slope = float(np.polyfit(g["semester_id"], g["sgpa"], 1)[0]) if len(g) > 1 else 0.0
        rows.append({"student_id": sid, "cgpa": float(g["cgpa"].iloc[-1]), "att_mean": float(g["att_mean"].mean()),
                     "internal_pct": float(g["internal_pct"].mean()), "sgpa_slope": slope,
                     "sgpa_std": float(g["sgpa"].std(ddof=0)), "fail_cum": float(g["fail_cnt"].sum()), "neg_fb": float(g["neg_fb"].sum())})
    return pd.DataFrame(rows)
