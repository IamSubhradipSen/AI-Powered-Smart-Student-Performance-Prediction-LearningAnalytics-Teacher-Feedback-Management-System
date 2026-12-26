"""Plotly figures for the analytics dashboards (pure functions: DataFrame in, Figure out)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

GRADE_ORDER = ["S", "A", "B", "C", "D", "E", "F"]
RISK_COLORS = {"Low": "#3BB273", "Moderate": "#F4B942", "High": "#E4572E"}
PALETTE = ["#6C8CF5", "#F58AB5", "#4CC9B0", "#F4B942", "#9B8CF5", "#E4572E", "#5FB0E8"]


def style(fig: go.Figure, dark: bool = False, height: int = 360, title: str | None = None) -> go.Figure:
    fg = "#E8EAF6" if dark else "#2B2D42"
    fig.update_layout(template="plotly_dark" if dark else "plotly_white", height=height, title=title or fig.layout.title.text,
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color=fg, family="Inter, Segoe UI, sans-serif"),
                      margin=dict(l=10, r=10, t=50 if (title or fig.layout.title.text) else 20, b=10), legend=dict(orientation="h", y=-0.2),
                      colorway=PALETTE)
    return fig


def _empty(msg: str = "No data to show") -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font=dict(size=14))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def marks_distribution(df: pd.DataFrame, col: str = "total_marks", dark: bool = False, accent: str = "#6C8CF5") -> go.Figure:
    if df.empty:
        return style(_empty(), dark)
    fig = px.histogram(df, x=col, nbins=20, color_discrete_sequence=[accent], marginal="box")
    fig.update_layout(xaxis_title="Total marks", yaxis_title="Students/subjects")
    return style(fig, dark, 380, "Marks distribution")


def attendance_distribution(df: pd.DataFrame, warn: float = 75.0, dark: bool = False, accent: str = "#4CC9B0") -> go.Figure:
    if df.empty:
        return style(_empty(), dark)
    fig = px.histogram(df, x="attendance_pct", nbins=20, color_discrete_sequence=[accent])
    fig.add_vline(x=warn, line_dash="dash", line_color="#E4572E", annotation_text=f"Warning {warn:.0f}%")
    fig.update_layout(xaxis_title="Attendance %", yaxis_title="Count")
    return style(fig, dark, 360, "Attendance distribution")


def grade_distribution(df: pd.DataFrame, dark: bool = False) -> go.Figure:
    if df.empty:
        return style(_empty(), dark)
    counts = df["grade"].value_counts().reindex(GRADE_ORDER, fill_value=0).reset_index()
    counts.columns = ["grade", "count"]
    fig = px.bar(counts, x="grade", y="count", color="grade", color_discrete_sequence=PALETTE, text="count")
    fig.update_layout(showlegend=False)
    return style(fig, dark, 340, "Grade distribution")


def cgpa_progression(sem: pd.DataFrame, dark: bool = False, accent: str = "#F58AB5") -> go.Figure:
    if sem.empty:
        return style(_empty(), dark)
    fig = go.Figure()
    fig.add_bar(x=sem["semester_id"], y=sem["sgpa"], name="SGPA", marker_color=accent, opacity=0.55)
    fig.add_scatter(x=sem["semester_id"], y=sem["cgpa"], name="CGPA", mode="lines+markers", line=dict(width=3, color="#6C8CF5"))
    fig.update_layout(xaxis_title="Semester", yaxis_title="Grade point", yaxis_range=[0, 10.5], xaxis=dict(dtick=1))
    return style(fig, dark, 360, "SGPA and CGPA progression")


def semester_comparison(sem: pd.DataFrame, dark: bool = False) -> go.Figure:
    if sem.empty:
        return style(_empty(), dark)
    g = sem.groupby("semester_id")["sgpa"].agg(["mean", "min", "max"]).reset_index()
    fig = go.Figure()
    fig.add_scatter(x=g["semester_id"], y=g["max"], mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=g["semester_id"], y=g["min"], mode="lines", line=dict(width=0), fill="tonexty", fillcolor="rgba(108,140,245,0.18)", name="Min-Max range")
    fig.add_scatter(x=g["semester_id"], y=g["mean"], mode="lines+markers", name="Average SGPA", line=dict(width=3, color="#6C8CF5"))
    fig.update_layout(xaxis_title="Semester", yaxis_title="SGPA", xaxis=dict(dtick=1))
    return style(fig, dark, 360, "Semester comparison (SGPA)")


def subject_comparison(df: pd.DataFrame, dark: bool = False) -> go.Figure:
    if df.empty:
        return style(_empty(), dark)
    fig = px.box(df, x="subject_name", y="total_marks", color="subject_name", color_discrete_sequence=PALETTE, points="outliers")
    fig.update_layout(showlegend=False, xaxis_title="", yaxis_title="Total marks")
    return style(fig, dark, 380, "Subject comparison")


def risk_distribution(counts: dict[str, int] | pd.Series, dark: bool = False) -> go.Figure:
    s = pd.Series(counts).reindex(["Low", "Moderate", "High"]).fillna(0)
    if s.sum() == 0:
        return style(_empty(), dark)
    fig = go.Figure(go.Bar(x=s.index, y=s.values, marker_color=[RISK_COLORS[k] for k in s.index], text=s.values.astype(int), textposition="outside"))
    fig.update_layout(xaxis_title="Estimated risk (next semester)", yaxis_title="Students")
    return style(fig, dark, 340, "Academic risk distribution")


def subject_semester_heatmap(df: pd.DataFrame, dark: bool = False) -> go.Figure:
    if df.empty:
        return style(_empty(), dark)
    key = "category" if "category" in df.columns else "subject_name"
    pivot = df.pivot_table(index=key, columns="semester_id", values="total_marks", aggfunc="mean").round(1)
    fig = px.imshow(pivot, text_auto=True, aspect="auto", color_continuous_scale="RdYlGn", labels=dict(x="Semester", y="", color="Avg marks"))
    return style(fig, dark, 360, "Average marks heatmap: course category x semester")


def class_heatmap(df: pd.DataFrame, dark: bool = False, max_students: int = 40) -> go.Figure:
    """Students x subjects marks heatmap for one semester (lowest performers first)."""
    if df.empty:
        return style(_empty(), dark)
    pivot = df.pivot_table(index="full_name", columns="subject_code", values="total_marks", aggfunc="mean")
    pivot = pivot.assign(_m=pivot.mean(axis=1)).sort_values("_m").drop(columns="_m").head(max_students)
    fig = px.imshow(pivot, aspect="auto", color_continuous_scale="RdYlGn", zmin=35, zmax=100, labels=dict(x="Subject", y="", color="Marks"))
    return style(fig, dark, max(360, 18 * len(pivot) + 120), f"Class performance heatmap (lowest {len(pivot)} students by average)")


def internal_assessment_comparison(comp: pd.DataFrame, dark: bool = False) -> go.Figure:
    if comp.empty:
        return style(_empty(), dark)
    d = comp.copy()
    d["pct"] = d["marks_obtained"] / d["max_marks"] * 100
    g = d.groupby(["subject_code", "component_name"])["pct"].mean().reset_index()
    fig = px.bar(g, x="component_name", y="pct", color="subject_code", barmode="group", color_discrete_sequence=PALETTE)
    fig.update_layout(xaxis_title="Assessment component", yaxis_title="Average score %", yaxis_range=[0, 100])
    return style(fig, dark, 380, "Internal assessment comparison")


def attendance_vs_marks(df: pd.DataFrame, dark: bool = False) -> tuple[go.Figure, float]:
    """Scatter with trend line; returns (figure, Pearson r)."""
    if df.empty or not {"attendance_pct", "total_marks"} <= set(df.columns):
        return style(_empty(), dark), float("nan")
    d = df.dropna(subset=["attendance_pct", "total_marks"])
    if len(d) < 3:
        return style(_empty(), dark), float("nan")
    r = float(np.corrcoef(d["attendance_pct"], d["total_marks"])[0, 1])
    fig = px.scatter(d, x="attendance_pct", y="total_marks", opacity=0.45, color_discrete_sequence=["#6C8CF5"])
    m, b = np.polyfit(d["attendance_pct"], d["total_marks"], 1)
    xs = np.array([d["attendance_pct"].min(), d["attendance_pct"].max()])
    fig.add_scatter(x=xs, y=m * xs + b, mode="lines", name="Trend", line=dict(color="#E4572E", width=3))
    fig.update_layout(xaxis_title="Attendance %", yaxis_title="Total marks")
    return style(fig, dark, 380, f"Attendance vs marks (r = {r:.2f})"), r


def attendance_trend(trend: pd.DataFrame, dark: bool = False) -> go.Figure:
    if trend.empty:
        return style(_empty(), dark)
    fig = px.line(trend, x="month_index", y="attendance_pct", color="subject_code", markers=True, color_discrete_sequence=PALETTE)
    fig.update_layout(xaxis_title="Month of semester", yaxis_title="Attendance %", yaxis_range=[0, 105], xaxis=dict(dtick=1))
    return style(fig, dark, 360, "Monthly attendance trend")


def feature_importance(imp: pd.DataFrame, dark: bool = False, top: int = 10, title: str = "Feature importance") -> go.Figure:
    if imp.empty:
        return style(_empty(), dark)
    d = imp.head(top).iloc[::-1]
    fig = px.bar(d, x="importance", y="label", orientation="h", color_discrete_sequence=["#9B8CF5"])
    fig.update_layout(xaxis_title="Importance", yaxis_title="")
    return style(fig, dark, 380, title)


def contributions_chart(contrib: pd.DataFrame, dark: bool = False, title: str = "What influenced this estimate") -> go.Figure:
    if contrib.empty:
        return style(_empty(), dark)
    d = contrib.iloc[::-1]
    colors = ["#3BB273" if v > 0 else "#E4572E" for v in d["contribution"]]
    fig = go.Figure(go.Bar(x=d["contribution"], y=d["label"], orientation="h", marker_color=colors))
    fig.update_layout(xaxis_title="Contribution (positive pushes the estimate up)", yaxis_title="")
    return style(fig, dark, 340, title)


def confusion_matrix_fig(cm: list[list[int]], labels: list[str], dark: bool = False) -> go.Figure:
    fig = px.imshow(np.array(cm), x=labels, y=labels, text_auto=True, color_continuous_scale="Blues", labels=dict(x="Predicted", y="Actual", color="Count"))
    return style(fig, dark, 340, "Confusion matrix (held-out students)")


def cluster_scatter(df: pd.DataFrame, dark: bool = False) -> go.Figure:
    if df.empty:
        return style(_empty(), dark)
    fig = px.scatter(df, x="att_mean", y="cgpa", color="cluster_name", hover_name="full_name", color_discrete_sequence=PALETTE,
                     labels={"att_mean": "Average attendance %", "cgpa": "CGPA", "cluster_name": "Cluster"})
    return style(fig, dark, 420, "Student performance clusters")


def gauge(value: float, title: str, maximum: float = 10.0, dark: bool = False, color: str = "#6C8CF5") -> go.Figure:
    fig = go.Figure(go.Indicator(mode="gauge+number", value=value, title={"text": title}, gauge={"axis": {"range": [0, maximum]}, "bar": {"color": color}}))
    return style(fig, dark, 230)


def diagnostic_notes(df: pd.DataFrame) -> list[str]:
    """Plain-language diagnostic observations (correlations)."""
    notes: list[str] = []
    need = {"attendance_pct", "total_marks", "internal_total"}
    if df.empty or not need <= set(df.columns):
        return notes
    d = df.dropna(subset=list(need))
    if len(d) < 10:
        return notes
    r_att = float(np.corrcoef(d["attendance_pct"], d["total_marks"])[0, 1])
    r_int = float(np.corrcoef(d["internal_total"], d["total_marks"])[0, 1])
    strength = lambda r: "strong" if abs(r) >= 0.6 else "moderate" if abs(r) >= 0.3 else "weak"  # noqa: E731
    notes.append(f"Attendance and total marks show a {strength(r_att)} {'positive' if r_att > 0 else 'negative'} association (r = {r_att:.2f}).")
    notes.append(f"Internal assessment marks and total marks show a {strength(r_int)} association (r = {r_int:.2f}) - internal marks are part of the total, so this is expected.")
    low_att = d[d["attendance_pct"] < 75]
    if len(low_att) >= 5:
        notes.append(f"Students/subjects with attendance below 75% average {low_att['total_marks'].mean():.1f} marks versus {d[d['attendance_pct'] >= 75]['total_marks'].mean():.1f} for the rest.")
    notes.append("Association is not causation: other factors (prior ability, effort) also influence both attendance and marks.")
    return notes


def prescriptive_actions(df: pd.DataFrame, warn: float = 75.0) -> list[str]:
    """Suggested actions for teachers based on the class data (to be reviewed by a person)."""
    if df.empty:
        return []
    out = []
    by_subj = df.groupby("subject_name")["total_marks"].mean().sort_values()
    out.append(f"Consider a revision or doubt-clearing session for {by_subj.index[0]} (lowest average: {by_subj.iloc[0]:.1f}).")
    low = df[df["attendance_pct"] < warn]["student_id"].nunique()
    if low:
        out.append(f"{low} student(s) have at least one subject below {warn:.0f}% attendance - a gentle reminder or conversation may help.")
    fails = df[df["grade"] == "F"]["student_id"].nunique()
    if fails:
        out.append(f"{fails} student(s) have a failing grade in at least one subject - consider offering supplementary support.")
    return out
