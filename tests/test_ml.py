import json

import numpy as np
import pandas as pd
import pytest

from src.authentication.access import AccessDeniedError
from src.ml import explain, models as M, predict
from src.ml import features as F
from tests.conftest import make_user


def test_next_semester_targets_are_the_following_semester(conn):
    ds = F.semester_dataset(conn)
    row = ds.iloc[5]
    nxt = conn.execute("SELECT sgpa FROM semester_results WHERE student_id=? AND semester_id=?", (row["student_id"], int(row["semester_id"]) + 1)).fetchone()[0]
    assert row["next_sgpa"] == nxt
    assert ds["semester_id"].max() == 7 and set(ds["next_risk"]) <= set(F.RISK_ORDER)      # last semester has no label -> excluded


def test_no_future_information_in_features(conn):
    ds = F.subject_dataset(conn)
    first = ds[ds["semester_id"] == 1]
    assert first[["prior_sgpa", "prior_cgpa", "prior_avg_total"]].isna().all().all()         # nothing before semester 1
    s2 = ds[(ds["student_id"] == "STU0001") & (ds["semester_id"] == 2)].iloc[0]
    s1_sgpa = conn.execute("SELECT sgpa FROM semester_results WHERE student_id='STU0001' AND semester_id=1").fetchone()[0]
    assert s2["prior_sgpa"] == s1_sgpa                                                          # uses semester 1, never semester 2 or later
    assert "total_marks" not in F.SUBJECT_NUMERIC and "final_exam_marks" not in F.SUBJECT_NUMERIC
    leaks = {"next_sgpa", "next_risk"} & set(F.SEMESTER_NUMERIC)
    assert not leaks


def test_class_balance_present(conn):
    counts = F.semester_dataset(conn)["next_risk"].value_counts()
    assert set(counts.index) == set(F.RISK_ORDER) and counts.min() > 30


def test_models_are_registered_versioned_and_loadable(tconn):
    reg = M.list_models(tconn)
    assert set(reg["task"]) == set(M.TASKS) and int(reg["is_active"].sum()) == len(M.TASKS)
    for task in M.TASKS:
        b = M.load_bundle(tconn, task)
        assert b is not None and b["version"].startswith("v") and b["task"] == task


def test_evaluation_metrics_are_reported_for_every_candidate(tconn):
    info = M.metrics_of(tconn, "marks")
    assert set(info["metrics"]) == {"Linear Regression", "Decision Tree", "Random Forest"}
    for m in info["metrics"].values():
        assert {"MAE", "MSE", "RMSE", "R2", "cv_rmse"} <= set(m) and m["RMSE"] == pytest.approx(np.sqrt(m["MSE"]), rel=1e-6)
    risk = M.metrics_of(tconn, "risk")["metrics"]
    for m in risk.values():
        assert {"accuracy", "precision_macro", "recall_macro", "f1_macro", "confusion_matrix"} <= set(m)
        assert np.array(m["confusion_matrix"]).shape == (3, 3)
    assert "silhouette" in M.metrics_of(tconn, "clusters")["metrics"]


def test_split_is_by_student_so_no_student_in_both_sets(tconn):
    df = F.semester_dataset(tconn)
    tr, te = M._split_by_student(df)
    assert not set(df.iloc[tr]["student_id"]) & set(df.iloc[te]["student_id"])


def test_pipeline_handles_missing_values_and_unseen_subject(tconn):
    b = M.load_bundle(tconn, "marks")
    df = F.subject_dataset(tconn).head(3).copy()
    df.loc[df.index[0], ["prior_sgpa", "prior_cgpa", "attendance_pct"]] = np.nan
    df.loc[df.index[1], ["category", "course_type"]] = ["XX", "Hologram"]
    pred = b["pipeline"].predict(df[b["features"]])
    assert len(pred) == 3 and np.isfinite(pred).all()


def test_predictions_in_valid_ranges_and_history_saved(tconn):
    me = make_user("student")
    out = predict.next_semester_outlook(tconn, me, "STU0001")
    assert 0 <= out["predicted_next_sgpa"] <= 10 and out["risk_label"] in F.RISK_ORDER
    assert sum(out["probabilities"].values()) == pytest.approx(1.0)
    assert "not a guarantee" in out["disclaimer"].lower()
    assert tconn.execute("SELECT COUNT(*) FROM ml_predictions WHERE student_id='STU0001'").fetchone()[0] >= 2
    n = tconn.execute("SELECT COUNT(*) FROM ml_predictions").fetchone()[0]
    predict.next_semester_outlook(tconn, me, "STU0001")                       # same day, same model -> no duplicate flood
    assert tconn.execute("SELECT COUNT(*) FROM ml_predictions").fetchone()[0] == n
    marks = predict.subject_marks_prediction(tconn, me, "STU0001", 8)
    assert len(marks) == 4 and marks["predicted_total"].between(0, 100).all()          # semester 8 has 4 courses


def test_predictions_respect_access_control(tconn):
    me = make_user("student")
    with pytest.raises(AccessDeniedError):
        predict.next_semester_outlook(tconn, me, "STU0002")
    with pytest.raises(AccessDeniedError):
        predict.subject_marks_prediction(tconn, me, "STU0002", 8)
    with pytest.raises(AccessDeniedError):
        predict.student_cluster(tconn, me, "STU0002")
    cohort = predict.cohort_outlook(tconn, me)
    assert cohort["student_id"].tolist() == ["STU0001"]                          # a student's "cohort" is only themselves
    t = make_user("teacher")
    allowed = set(predict.cohort_outlook(tconn, t)["student_id"])
    from src.authentication import access
    assert allowed == set(access.accessible_student_ids(tconn, t))


def test_shap_explanation_and_fallback(tconn, monkeypatch):
    b = M.load_bundle(tconn, "risk")
    row = F.semester_dataset(tconn, include_unlabelled=True).tail(1)
    e = explain.explain_prediction(b, row, "High")
    assert e["method"] in ("SHAP", "Occlusion (SHAP unavailable)") and len(e["contributions"]) > 0
    monkeypatch.setattr(explain, "SHAP_AVAILABLE", False)
    e2 = explain.explain_prediction(b, row, "High")
    assert e2["method"].startswith("Occlusion") and (e2["contributions"]["contribution"].abs() > 0).any()
    imp, method = explain.global_importance(b, F.semester_dataset(tconn))
    assert not imp.empty and "Permutation" in method
    assert explain.plain_language(e2)


def test_clusters_are_named_and_cover_all_students(tconn):
    df, centers = predict.cluster_assignments(tconn, make_user("admin"))
    assert len(df) == 100 and df["cluster_name"].nunique() == len(centers) >= 3
    assert centers["name"].is_unique


def test_retraining_creates_new_version_and_keeps_old(tconn):
    before = M.list_models(tconn)
    import time; time.sleep(1.1)
    M.train_all(tconn, created_by="U_ADMIN", quick=True)
    after = M.list_models(tconn)
    assert len(after) == len(before) + len(M.TASKS)
    assert int(after["is_active"].sum()) == len(M.TASKS)
    old = before[before["task"] == "risk"].iloc[0]["model_id"]
    M.activate_model(tconn, int(old), "U_ADMIN")
    assert int(M.list_models(tconn).query("task=='risk' and is_active==1")["model_id"].iloc[0]) == int(old)


def test_missing_or_corrupt_model_file_triggers_safe_retrain(tconn):
    row = tconn.execute("SELECT path FROM ml_models WHERE task='next_sgpa' AND is_active=1").fetchone()
    (M.models_dir() / row[0]).write_bytes(b"corrupt")
    M._CACHE.clear()
    assert M.load_bundle(tconn, "next_sgpa") is None
    assert M.ensure_models(tconn, quick=True) is True
    assert M.load_bundle(tconn, "next_sgpa") is not None


def test_what_if_responds_to_inputs(tconn):
    me = make_user("student")
    subj = tconn.execute("SELECT subject_id FROM subject_results WHERE student_id='STU0001' AND semester_id=8 LIMIT 1").fetchone()[0]
    lo = predict.what_if_marks(tconn, me, "STU0001", subj, 20, 60)["predicted_total"]
    hi = predict.what_if_marks(tconn, me, "STU0001", subj, 55, 95)["predicted_total"]
    assert hi > lo
