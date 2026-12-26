"""Training, evaluation, persistence (joblib), versioning and prediction history."""
from __future__ import annotations

import json
import sqlite3
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score, mean_absolute_error, mean_squared_error,
                             precision_score, r2_score, recall_score, roc_auc_score, silhouette_score)
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

from src.database.audit import record_audit, utc_now_iso
from src.database.connection import PROJECT_ROOT
from src.ml import features as F

MODELS_DIR = PROJECT_ROOT / "models"
TASKS = {
    "marks": "Subject marks prediction (before the final exam)",
    "next_sgpa": "Next-semester SGPA forecast",
    "risk": "Next-semester academic risk classification",
    "clusters": "Student performance clusters (K-Means)",
}
LIMITATIONS = ("Models are trained on SYNTHETIC demonstration data. Metrics describe how well the models fit this synthetic data "
               "and do not represent real-world accuracy. Predictions are estimates to support conversations, never guaranteed "
               "outcomes, and must not be used for automatic decisions about students.")


def models_dir() -> Path:
    d = MODELS_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def _preprocessor(numeric: list[str], categorical: list[str], scale: bool) -> ColumnTransformer:
    num_steps: list[tuple[str, Any]] = [("impute", SimpleImputer(strategy="median", add_indicator=True))]
    if scale:
        num_steps.append(("scale", StandardScaler()))
    transformers: list[tuple[str, Any, list[str]]] = [("num", Pipeline(num_steps), numeric)]
    if categorical:
        transformers.append(("cat", OneHotEncoder(handle_unknown="ignore"), categorical))
    return ColumnTransformer(transformers)


def _pipeline(model: Any, numeric: list[str], categorical: list[str], scale: bool) -> Pipeline:
    return Pipeline([("prep", _preprocessor(numeric, categorical, scale)), ("model", model)])


def _regression_candidates(quick: bool) -> dict[str, Any]:
    n = 60 if quick else 250
    return {
        "Linear Regression": (LinearRegression(), True),
        "Decision Tree": (DecisionTreeRegressor(max_depth=6, min_samples_leaf=8, random_state=42), False),
        "Random Forest": (RandomForestRegressor(n_estimators=n, min_samples_leaf=3, random_state=42, n_jobs=1), False),
    }


def _classification_candidates(quick: bool) -> dict[str, Any]:
    n = 60 if quick else 250
    return {
        "Logistic Regression": (LogisticRegression(max_iter=2000, class_weight="balanced"), True),
        "Decision Tree": (DecisionTreeClassifier(max_depth=5, min_samples_leaf=8, class_weight="balanced", random_state=42), False),
        "Random Forest": (RandomForestClassifier(n_estimators=n, min_samples_leaf=3, class_weight="balanced_subsample",
                                                 random_state=42, n_jobs=1), False),
    }


def _regression_metrics(y_true, y_pred) -> dict[str, float]:
    mse = mean_squared_error(y_true, y_pred)
    return {"MAE": float(mean_absolute_error(y_true, y_pred)), "MSE": float(mse), "RMSE": float(np.sqrt(mse)), "R2": float(r2_score(y_true, y_pred))}


def _classification_metrics(y_true, y_pred, proba, classes: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision_macro": float(precision_score(y_true, y_pred, average="macro", zero_division=0)),
        "recall_macro": float(recall_score(y_true, y_pred, average="macro", zero_division=0)),
        "f1_macro": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=classes).tolist(), "labels": classes,
    }
    try:
        present = [c for c in classes if c in set(y_true)]
        if len(present) == len(classes):
            out["roc_auc_ovr"] = float(roc_auc_score(y_true, proba, multi_class="ovr", labels=classes))
    except ValueError:
        pass
    return out


def _split_by_student(df: pd.DataFrame, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=seed)
    return next(gss.split(df, groups=df["student_id"]))


def _train_supervised(df: pd.DataFrame, target: str, numeric: list[str], categorical: list[str], kind: str, quick: bool) -> dict[str, Any]:
    cols = numeric + categorical
    df = df.dropna(subset=[target]).reset_index(drop=True)
    X, y, groups = df[cols], df[target], df["student_id"]
    tr, te = _split_by_student(df)
    candidates = _regression_candidates(quick) if kind == "regression" else _classification_candidates(quick)
    cv = GroupKFold(n_splits=5)
    scoring = "neg_root_mean_squared_error" if kind == "regression" else "f1_macro"
    results: dict[str, dict[str, Any]] = {}
    for name, (est, scale) in candidates.items():
        pipe = _pipeline(est, numeric, categorical, scale)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            cv_scores = cross_val_score(pipe, X.iloc[tr], y.iloc[tr], groups=groups.iloc[tr], cv=cv, scoring=scoring)
            pipe.fit(X.iloc[tr], y.iloc[tr])
        pred = pipe.predict(X.iloc[te])
        if kind == "regression":
            m = _regression_metrics(y.iloc[te], pred)
            m["cv_rmse"] = float(-cv_scores.mean())
            m["cv_rmse_std"] = float(cv_scores.std())
            m["_score"] = -m["cv_rmse"]
        else:
            classes = F.RISK_ORDER
            proba_raw = pipe.predict_proba(X.iloc[te])
            order = [list(pipe.classes_).index(c) for c in classes if c in pipe.classes_]
            proba = proba_raw[:, order] if len(order) == len(classes) else proba_raw
            m = _classification_metrics(y.iloc[te], pred, proba, classes)
            m["cv_f1_macro"] = float(cv_scores.mean())
            m["cv_f1_macro_std"] = float(cv_scores.std())
            m["_score"] = m["cv_f1_macro"]
        results[name] = m
    best = max(results, key=lambda k: results[k]["_score"])
    est, scale = candidates[best]
    final = _pipeline(est, numeric, categorical, scale).fit(X, y)  # refit on all rows for deployment
    return {"pipeline": final, "algorithm": best, "metrics": {k: {a: b for a, b in v.items() if a != "_score"} for k, v in results.items()},
            "n_rows": int(len(df)), "n_students": int(df["student_id"].nunique()), "n_test_students": int(df.iloc[te]["student_id"].nunique()),
            "features": cols, "numeric": numeric, "categorical": categorical, "background": X.sample(min(150, len(X)), random_state=1)}


def _train_clusters(profiles: pd.DataFrame) -> dict[str, Any]:
    X = profiles[F.CLUSTER_FEATURES].fillna(0.0)
    scaler = StandardScaler().fit(X)
    Z = scaler.transform(X)
    best = None
    scores: dict[int, float] = {}
    for k in (3, 4, 5):
        km = KMeans(n_clusters=k, n_init=10, random_state=42).fit(Z)
        sc = float(silhouette_score(Z, km.labels_))
        scores[k] = sc
        if best is None or sc > best[0]:
            best = (sc, k, km)
    sc, k, km = best  # type: ignore[misc]
    centers = pd.DataFrame(scaler.inverse_transform(km.cluster_centers_), columns=F.CLUSTER_FEATURES)
    names = name_clusters(centers)
    centers["cluster"] = range(k)
    centers["name"] = names
    centers["students"] = np.bincount(km.labels_, minlength=k)
    return {"scaler": scaler, "kmeans": km, "centers": centers, "names": names, "silhouette": sc, "silhouette_by_k": scores,
            "k": k, "features": F.CLUSTER_FEATURES, "n_rows": int(len(profiles))}


def name_clusters(centers: pd.DataFrame) -> list[str]:
    """Plain-language names from cluster centres (ranked by CGPA, with attendance/trend qualifiers)."""
    order = centers["cgpa"].rank(ascending=False, method="first").astype(int).tolist()
    k = len(centers)
    base = {1: "High achievers", k: "Needs academic support"}
    middle = ["Steady performers", "Developing performers", "Inconsistent performers"]
    names, mi = [], 0
    for i, rank in enumerate(order):
        if rank in base and not (k == 1):
            n = base[rank]
        else:
            n = middle[min(mi, len(middle) - 1)]; mi += 1
        row = centers.iloc[i]
        tags = []
        if row["att_mean"] < 75:
            tags.append("low attendance")
        if row["sgpa_slope"] > 0.15:
            tags.append("improving")
        elif row["sgpa_slope"] < -0.15:
            tags.append("declining")
        names.append(n + (f" ({', '.join(tags)})" if tags else ""))
    seen: dict[str, int] = {}
    for i, n in enumerate(names):  # keep names unique
        seen[n] = seen.get(n, 0) + 1
        if seen[n] > 1:
            names[i] = f"{n} #{seen[n]}"
    return names


# ------------------------------------------------------------------------------------ registry
def _register(conn: sqlite3.Connection, task: str, version: str, algorithm: str, metrics: dict, params: dict, path: Path,
              n_train: int, created_by: str | None, notes: str = "") -> None:
    conn.execute("UPDATE ml_models SET is_active=0 WHERE task=?", (task,))
    conn.execute("INSERT INTO ml_models(task, version, algorithm, metrics_json, params_json, path, n_train, created_at, created_by, is_active, notes) "
                 "VALUES (?,?,?,?,?,?,?,?,?,1,?)",
                 (task, version, algorithm, json.dumps(metrics, default=float), json.dumps(params, default=str), str(path.name),
                  n_train, utc_now_iso(), created_by, notes))


def train_all(conn: sqlite3.Connection, created_by: str | None = None, quick: bool = False, directory: Path | None = None) -> dict[str, dict]:
    """Train every model, save with joblib, register new active versions. Returns a summary per task."""
    out_dir = directory or models_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    version = datetime.now().strftime("v%Y%m%d-%H%M%S")
    summary: dict[str, dict] = {}
    subj, sem = F.subject_dataset(conn), F.semester_dataset(conn)
    jobs = [("marks", subj, "total_marks", F.SUBJECT_NUMERIC, F.SUBJECT_CATEGORICAL, "regression"),
            ("next_sgpa", sem, "next_sgpa", F.SEMESTER_NUMERIC, [], "regression"),
            ("risk", sem, "next_risk", F.SEMESTER_NUMERIC, [], "classification")]
    for task, df, target, num, cat, kind in jobs:
        res = _train_supervised(df, target, num, cat, kind, quick)
        path = out_dir / f"{task}_{version}.joblib"
        bundle = {"task": task, "version": version, "kind": kind, "algorithm": res["algorithm"], "pipeline": res["pipeline"],
                  "features": res["features"], "numeric": res["numeric"], "categorical": res["categorical"], "background": res["background"],
                  "classes": F.RISK_ORDER if kind == "classification" else None, "trained_at": utc_now_iso()}
        joblib.dump(bundle, path)
        params = {"split": "80/20 by student (GroupShuffleSplit)", "cv": "GroupKFold(5) on training students",
                  "n_rows": res["n_rows"], "n_students": res["n_students"], "n_test_students": res["n_test_students"], "features": res["features"]}
        _register(conn, task, version, res["algorithm"], res["metrics"], params, path, res["n_rows"], created_by, LIMITATIONS)
        summary[task] = {"algorithm": res["algorithm"], "metrics": res["metrics"][res["algorithm"]], "all_metrics": res["metrics"]}
    cl = _train_clusters(F.student_profiles(conn))
    path = out_dir / f"clusters_{version}.joblib"
    joblib.dump({"task": "clusters", "version": version, **{k: cl[k] for k in ("scaler", "kmeans", "centers", "names", "features", "k")}}, path)
    _register(conn, "clusters", version, f"K-Means (k={cl['k']})",
              {"silhouette": cl["silhouette"], "silhouette_by_k": cl["silhouette_by_k"]},
              {"features": cl["features"], "k": cl["k"], "cluster_names": cl["names"]}, path, cl["n_rows"], created_by, LIMITATIONS)
    summary["clusters"] = {"algorithm": f"K-Means (k={cl['k']})", "metrics": {"silhouette": cl["silhouette"]}}
    record_audit(conn, created_by, "ml_models_trained", "ml_models", version, {"tasks": list(summary)})
    conn.commit()
    return summary


def list_models(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT model_id, task, version, algorithm, n_train, created_at, created_by, is_active, metrics_json "
                             "FROM ml_models ORDER BY created_at DESC, model_id DESC", conn)


def activate_model(conn: sqlite3.Connection, model_id: int, actor: str | None) -> None:
    row = conn.execute("SELECT task FROM ml_models WHERE model_id=?", (model_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown model")
    conn.execute("UPDATE ml_models SET is_active=0 WHERE task=?", (row[0],))
    conn.execute("UPDATE ml_models SET is_active=1 WHERE model_id=?", (model_id,))
    record_audit(conn, actor, "ml_model_activated", "ml_models", str(model_id))
    conn.commit()


_CACHE: dict[str, tuple[str, dict]] = {}


def load_bundle(conn: sqlite3.Connection, task: str, directory: Path | None = None) -> dict | None:
    row = conn.execute("SELECT path, version FROM ml_models WHERE task=? AND is_active=1 ORDER BY model_id DESC LIMIT 1", (task,)).fetchone()
    if row is None:
        return None
    path = (directory or models_dir()) / row[0]
    key = f"{path}"
    if key in _CACHE and _CACHE[key][0] == row[1]:
        return _CACHE[key][1]
    if not path.exists():
        return None
    try:
        bundle = joblib.load(path)
    except Exception:  # corrupt or saved with an incompatible scikit-learn version -> caller retrains
        return None
    _CACHE[key] = (row[1], bundle)
    return bundle


def ensure_models(conn: sqlite3.Connection, created_by: str | None = "system", quick: bool = True) -> bool:
    """Make sure usable active models exist; train quickly if not. Returns True if training happened."""
    if all(load_bundle(conn, t) is not None for t in TASKS):
        return False
    train_all(conn, created_by=created_by, quick=quick)
    return True


def metrics_of(conn: sqlite3.Connection, task: str) -> dict | None:
    row = conn.execute("SELECT metrics_json, algorithm, version, params_json FROM ml_models WHERE task=? AND is_active=1 ORDER BY model_id DESC LIMIT 1",
                       (task,)).fetchone()
    if row is None:
        return None
    return {"metrics": json.loads(row[0]), "algorithm": row[1], "version": row[2], "params": json.loads(row[3] or "{}")}


def save_prediction(conn: sqlite3.Connection, actor: str | None, student_id: str, task: str, semester_id: int | None,
                    prediction: float | None, label: str | None, probabilities: dict | None, version: str, subject_id: str | None = None) -> None:
    """Prediction history (one row per student/task/subject/semester/model per day)."""
    day = utc_now_iso()[:10]
    exists = conn.execute(
        "SELECT 1 FROM ml_predictions WHERE student_id=? AND task=? AND COALESCE(subject_id,'')=COALESCE(?, '') AND COALESCE(semester_id,0)=COALESCE(?,0) "
        "AND model_version=? AND substr(created_at,1,10)=?", (student_id, task, subject_id, semester_id, version, day)).fetchone()
    if exists:
        return
    conn.execute("INSERT INTO ml_predictions(student_id, subject_id, semester_id, task, prediction, label, probabilities_json, model_version, created_at, created_by) "
                 "VALUES (?,?,?,?,?,?,?,?,?,?)", (student_id, subject_id, semester_id, task, prediction, label,
                                                  json.dumps(probabilities) if probabilities else None, version, utc_now_iso(), actor))
