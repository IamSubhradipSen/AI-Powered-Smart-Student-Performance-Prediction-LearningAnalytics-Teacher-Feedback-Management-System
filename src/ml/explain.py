"""Explainable AI: SHAP (preferred) with a permutation/occlusion fallback if SHAP is unavailable."""
from __future__ import annotations

import warnings
from typing import Any

import numpy as np
import pandas as pd

from src.ml import features as F

try:  # SHAP is optional at runtime so the app still works if it cannot be installed
    import shap  # type: ignore
    SHAP_AVAILABLE = True
except Exception:  # pragma: no cover
    shap = None  # type: ignore
    SHAP_AVAILABLE = False


def _base_name(transformed: str, original: list[str]) -> str:
    name = transformed.split("__", 1)[-1]
    if name.startswith("missingindicator_"):
        return name[len("missingindicator_"):]
    for col in original:
        if name == col or name.startswith(col + "_"):
            return col
    return name


def _transformed(bundle: dict, X: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    prep = bundle["pipeline"].named_steps["prep"]
    Z = prep.transform(X[bundle["features"]])
    Z = Z.toarray() if hasattr(Z, "toarray") else np.asarray(Z)
    return Z.astype(float), [str(n) for n in prep.get_feature_names_out()]


def _class_index(bundle: dict, label: str | None) -> int:
    classes = list(bundle["pipeline"].named_steps["model"].classes_)
    return classes.index(label) if label in classes else 0


def _shap_values(bundle: dict, Z: np.ndarray, background: np.ndarray, class_label: str | None) -> tuple[np.ndarray, float]:
    model = bundle["pipeline"].named_steps["model"]
    name = type(model).__name__
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if name.startswith(("RandomForest", "DecisionTree")):
            explainer = shap.TreeExplainer(model)
            sv = explainer.shap_values(Z)
            base = explainer.expected_value
        else:
            explainer = shap.LinearExplainer(model, background)
            sv = explainer.shap_values(Z)
            base = explainer.expected_value
    ci = _class_index(bundle, class_label) if bundle["kind"] == "classification" else 0
    if isinstance(sv, list):
        values = np.asarray(sv[ci])
        base_v = float(np.atleast_1d(base)[ci])
    else:
        sv = np.asarray(sv)
        if sv.ndim == 3:
            values = sv[:, :, ci]
            base_v = float(np.atleast_1d(base)[ci])
        else:
            values = sv
            base_v = float(np.atleast_1d(base)[0])
    return values, base_v


def _score(bundle: dict, X: pd.DataFrame, class_label: str | None) -> np.ndarray:
    pipe = bundle["pipeline"]
    if bundle["kind"] == "classification":
        return pipe.predict_proba(X[bundle["features"]])[:, _class_index(bundle, class_label)]
    return pipe.predict(X[bundle["features"]])


def _occlusion(bundle: dict, X_row: pd.DataFrame, class_label: str | None) -> tuple[dict[str, float], float, float]:
    """Fallback: change in prediction when a feature is replaced by its typical (median) value."""
    bg = bundle["background"]
    base_pred = float(_score(bundle, X_row, class_label)[0])
    contrib: dict[str, float] = {}
    for col in bundle["features"]:
        alt = X_row.copy()
        alt[col] = bg[col].mode().iloc[0] if col in bundle["categorical"] else bg[col].median()
        contrib[col] = base_pred - float(_score(bundle, alt, class_label)[0])
    ref = float(_score(bundle, bg, class_label).mean())
    return contrib, ref, base_pred


def explain_prediction(bundle: dict, X_row: pd.DataFrame, class_label: str | None = None, top_n: int = 8) -> dict[str, Any]:
    """Per-feature contributions for one prediction. For classification, contributions refer to ``class_label``."""
    X_row = X_row[bundle["features"]].head(1)
    method = "SHAP"
    try:
        if not SHAP_AVAILABLE:
            raise RuntimeError("shap not installed")
        Z, names = _transformed(bundle, X_row)
        bgZ, _ = _transformed(bundle, bundle["background"])
        values, base = _shap_values(bundle, Z, bgZ[:100], class_label)
        agg: dict[str, float] = {}
        for n, v in zip(names, values[0]):
            key = _base_name(n, bundle["features"])
            agg[key] = agg.get(key, 0.0) + float(v)
        prediction = base + sum(agg.values())
    except Exception:
        agg, base, prediction = _occlusion(bundle, X_row, class_label)
        method = "Occlusion (SHAP unavailable)"
    rows = []
    for feat, c in agg.items():
        raw = X_row.iloc[0][feat]
        rows.append({"feature": feat, "label": F.pretty(feat), "value": None if pd.isna(raw) else raw, "contribution": float(c)})
    df = pd.DataFrame(rows)
    df = df.reindex(df["contribution"].abs().sort_values(ascending=False).index).head(top_n).reset_index(drop=True)
    return {"method": method, "base_value": float(base), "prediction_value": float(prediction), "contributions": df, "class_label": class_label}


def global_importance(bundle: dict, X: pd.DataFrame, max_rows: int = 300) -> tuple[pd.DataFrame, str]:
    """Mean absolute contribution per original feature (SHAP if possible, else model/permutation importance)."""
    X = X[bundle["features"]].head(max_rows)
    try:
        if not SHAP_AVAILABLE:
            raise RuntimeError("shap not installed")
        Z, names = _transformed(bundle, X)
        bgZ, _ = _transformed(bundle, bundle["background"])
        label = "High" if bundle["kind"] == "classification" else None
        values, _ = _shap_values(bundle, Z, bgZ[:100], label)
        agg: dict[str, float] = {}
        abs_mean = np.abs(values).mean(axis=0)
        for n, v in zip(names, abs_mean):
            key = _base_name(n, bundle["features"])
            agg[key] = agg.get(key, 0.0) + float(v)
        method = "Mean |SHAP value|"
    except Exception:
        from sklearn.inspection import permutation_importance
        pipe = bundle["pipeline"]
        y_pred = pipe.predict(X)
        res = permutation_importance(pipe, X, y_pred, n_repeats=3, random_state=0, scoring=None) if False else None
        agg = {}
        base = _score(bundle, X, "High" if bundle["kind"] == "classification" else None)
        rng = np.random.default_rng(0)
        for col in bundle["features"]:
            shuffled = X.copy()
            shuffled[col] = rng.permutation(shuffled[col].to_numpy())
            agg[col] = float(np.abs(base - _score(bundle, shuffled, "High" if bundle["kind"] == "classification" else None)).mean())
        method = "Permutation importance (SHAP unavailable)"
    df = pd.DataFrame({"feature": list(agg), "importance": list(agg.values())})
    df["label"] = df["feature"].map(F.pretty)
    return df.sort_values("importance", ascending=False).reset_index(drop=True), method


def plain_language(explanation: dict[str, Any], unit: str = "") -> list[str]:
    """Turn the contributions into sentences a student or teacher can read."""
    lines = []
    for _, r in explanation["contributions"].head(5).iterrows():
        direction = "raised" if r["contribution"] > 0 else "lowered"
        val = r["value"]
        shown = f" ({val:.1f})" if isinstance(val, (int, float, np.floating)) and not pd.isna(val) else (f" ({val})" if val is not None else "")
        lines.append(f"{r['label']}{shown} {direction} the estimate by {abs(r['contribution']):.2f}{unit}.")
    return lines
