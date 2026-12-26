"""Prediction services with access control and prediction history. Predictions are estimates, not decisions."""
from __future__ import annotations

import sqlite3
from typing import Any

import numpy as np
import pandas as pd

from src.authentication import access
from src.authentication.service import AuthUser
from src.ml import explain as X
from src.ml import features as F
from src.ml import models as M
from src.services import settings as cfg

DISCLAIMER = ("This is a statistical estimate from synthetic demo data. It is not a guarantee and must not be used for automatic "
              "academic decisions. Please discuss it with a teacher or advisor.")


def _bundle(conn: sqlite3.Connection, task: str) -> dict:
    b = M.load_bundle(conn, task)
    if b is None:
        M.ensure_models(conn)
        b = M.load_bundle(conn, task)
    if b is None:
        raise RuntimeError("Prediction models are not available. Ask an administrator to train them.")
    return b


def _latest_semester_rows(df: pd.DataFrame) -> pd.DataFrame:
    idx = df.groupby("student_id")["semester_id"].idxmax()
    return df.loc[idx].reset_index(drop=True)


def next_semester_outlook(conn: sqlite3.Connection, user: AuthUser, student_id: str, save: bool = True, explain: bool = True) -> dict[str, Any]:
    """Forecast next SGPA and risk category for one student from history up to their latest semester."""
    access.require_student_access(conn, user, student_id)
    hist = F.semester_dataset(conn, include_unlabelled=True)
    rows = hist[hist["student_id"] == student_id]
    if rows.empty:
        return {"available": False, "reason": "No semester results yet.", "disclaimer": DISCLAIMER}
    row = rows.sort_values("semester_id").tail(1)
    reg, clf = _bundle(conn, "next_sgpa"), _bundle(conn, "risk")
    sgpa_pred = float(np.clip(reg["pipeline"].predict(row[reg["features"]])[0], 0, 10))
    proba = clf["pipeline"].predict_proba(row[clf["features"]])[0]
    classes = list(clf["pipeline"].named_steps["model"].classes_)
    probs = {c: float(p) for c, p in zip(classes, proba)}
    label = max(probs, key=probs.get)
    out: dict[str, Any] = {"available": True, "student_id": student_id, "based_on_semester": int(row["semester_id"].iloc[0]),
                           "predicted_next_sgpa": round(sgpa_pred, 2), "risk_label": label, "probabilities": probs,
                           "latest_sgpa": float(row["sgpa"].iloc[0]), "model_versions": {"next_sgpa": reg["version"], "risk": clf["version"]},
                           "algorithms": {"next_sgpa": reg["algorithm"], "risk": clf["algorithm"]}, "disclaimer": DISCLAIMER}
    if explain:
        out["explanation_risk"] = X.explain_prediction(clf, row, class_label="High")
        out["explanation_sgpa"] = X.explain_prediction(reg, row)
    if save:
        M.save_prediction(conn, user.user_id, student_id, "next_sgpa", int(row["semester_id"].iloc[0]) + 1, sgpa_pred, None, None, reg["version"])
        M.save_prediction(conn, user.user_id, student_id, "risk", int(row["semester_id"].iloc[0]) + 1, probs.get("High"), label, probs, clf["version"])
        conn.commit()
    return out


def subject_marks_prediction(conn: sqlite3.Connection, user: AuthUser, student_id: str, semester_id: int, save: bool = False) -> pd.DataFrame:
    """Predicted total per subject (from pre-final data) next to the recorded total."""
    access.require_student_access(conn, user, student_id)
    df = F.subject_dataset(conn)
    rows = df[(df["student_id"] == student_id) & (df["semester_id"] == semester_id)].copy()
    if rows.empty:
        return rows
    b = _bundle(conn, "marks")
    rows["predicted_total"] = np.clip(b["pipeline"].predict(rows[b["features"]]), 0, 100).round(1)
    scale = cfg.load_grade_scale(conn)
    rows["predicted_grade"] = rows["predicted_total"].map(lambda t: cfg.grade_for(float(t), scale).grade)
    rows["difference"] = (rows["total_marks"] - rows["predicted_total"]).round(1)
    if save:
        for _, r in rows.iterrows():
            M.save_prediction(conn, user.user_id, student_id, "marks", semester_id, float(r["predicted_total"]), r["predicted_grade"], None,
                              b["version"], subject_id=r["subject_id"])
        conn.commit()
    return rows[["subject_id", "subject_code", "subject_name", "internal_total", "attendance_pct", "predicted_total", "predicted_grade", "total_marks", "difference"]]


def what_if_marks(conn: sqlite3.Connection, user: AuthUser, student_id: str, subject_id: str, internal_total: float,
                  attendance_pct: float) -> dict[str, Any]:
    """Estimate a subject total if internal marks / attendance were different (exploration only)."""
    access.require_student_access(conn, user, student_id)
    df = F.subject_dataset(conn)
    row = df[(df["student_id"] == student_id) & (df["subject_id"] == subject_id)].tail(1).copy()
    if row.empty:
        raise ValueError("No data for this subject.")
    b = _bundle(conn, "marks")
    ratio = internal_total / max(float(row["internal_total"].iloc[0]), 1e-6)
    row["internal_tests"] = row["internal_tests"] * ratio
    row["coursework"] = row["coursework"] * ratio
    row["internal_total"] = internal_total
    row["attendance_pct"] = attendance_pct
    pred = float(np.clip(b["pipeline"].predict(row[b["features"]])[0], 0, 100))
    scale = cfg.load_grade_scale(conn)
    return {"predicted_total": round(pred, 1), "predicted_grade": cfg.grade_for(pred, scale).grade, "disclaimer": DISCLAIMER}


def cohort_outlook(conn: sqlite3.Connection, user: AuthUser, section: str | None = None, save: bool = False) -> pd.DataFrame:
    """Next-semester forecast for every student the user may see (batch, no per-student explanation)."""
    ids = access.accessible_student_ids(conn, user)
    if section and section != "All":
        sec_ids = {r[0] for r in conn.execute("SELECT student_id FROM students WHERE section=?", (section,))}
        ids = [i for i in ids if i in sec_ids]
    if not ids:
        return pd.DataFrame(columns=["student_id", "full_name", "section", "latest_sgpa", "predicted_next_sgpa", "risk_label", "p_high", "p_moderate"])
    hist = F.semester_dataset(conn, include_unlabelled=True)
    latest = _latest_semester_rows(hist[hist["student_id"].isin(ids)])
    reg, clf = _bundle(conn, "next_sgpa"), _bundle(conn, "risk")
    latest["predicted_next_sgpa"] = np.clip(reg["pipeline"].predict(latest[reg["features"]]), 0, 10).round(2)
    proba = clf["pipeline"].predict_proba(latest[clf["features"]])
    classes = list(clf["pipeline"].named_steps["model"].classes_)
    pdf = pd.DataFrame(proba, columns=classes)
    latest["risk_label"] = [classes[i] for i in proba.argmax(axis=1)]
    latest["p_high"] = pdf.get("High", 0).round(3).to_numpy()
    latest["p_moderate"] = pdf.get("Moderate", 0).round(3).to_numpy()
    names = pd.read_sql_query("SELECT student_id, full_name, section FROM students", conn)
    out = latest.merge(names, on="student_id").rename(columns={"sgpa": "latest_sgpa"})
    out = out[["student_id", "full_name", "section", "semester_id", "latest_sgpa", "predicted_next_sgpa", "risk_label", "p_high", "p_moderate",
               "att_mean", "internal_pct", "fail_cum", "neg_fb_cum"]]
    if save:
        for _, r in out.iterrows():
            M.save_prediction(conn, user.user_id, r["student_id"], "risk", int(r["semester_id"]) + 1, float(r["p_high"]), r["risk_label"],
                              None, reg["version"])
        conn.commit()
    return out.sort_values("p_high", ascending=False).reset_index(drop=True)


def student_cluster(conn: sqlite3.Connection, user: AuthUser, student_id: str) -> dict[str, Any] | None:
    access.require_student_access(conn, user, student_id)
    b = _bundle(conn, "clusters")
    prof = F.student_profiles(conn)
    row = prof[prof["student_id"] == student_id]
    if row.empty:
        return None
    z = b["scaler"].transform(row[b["features"]].fillna(0.0))
    cid = int(b["kmeans"].predict(z)[0])
    return {"cluster": cid, "name": b["names"][cid], "profile": row.iloc[0].to_dict(), "centers": b["centers"]}


def cluster_assignments(conn: sqlite3.Connection, user: AuthUser, section: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(students with cluster names, cluster centre table) for the students the user may see."""
    ids = access.accessible_student_ids(conn, user)
    if section and section != "All":
        sec_ids = {r[0] for r in conn.execute("SELECT student_id FROM students WHERE section=?", (section,))}
        ids = [i for i in ids if i in sec_ids]
    b = _bundle(conn, "clusters")
    prof = F.student_profiles(conn)
    prof = prof[prof["student_id"].isin(ids)].reset_index(drop=True)
    if prof.empty:
        return prof, b["centers"]
    z = b["scaler"].transform(prof[b["features"]].fillna(0.0))
    prof["cluster"] = b["kmeans"].predict(z)
    prof["cluster_name"] = prof["cluster"].map(lambda c: b["names"][int(c)])
    names = pd.read_sql_query("SELECT student_id, full_name, section FROM students", conn)
    return prof.merge(names, on="student_id"), b["centers"]


def model_feature_importance(conn: sqlite3.Connection, task: str) -> tuple[pd.DataFrame, str]:
    b = _bundle(conn, task)
    data = F.subject_dataset(conn) if task == "marks" else F.semester_dataset(conn)
    return X.global_importance(b, data)
