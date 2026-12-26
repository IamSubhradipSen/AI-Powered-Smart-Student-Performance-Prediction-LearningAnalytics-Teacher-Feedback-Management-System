"""Shared UI kit: themes (student / teacher / admin, light + dark), cards, badges, downloads, helpers."""
from __future__ import annotations

import html
from contextlib import contextmanager
from typing import Any, Iterator

import pandas as pd
import streamlit as st

from src.authentication.service import AuthUser
from src.database.connection import db_session

THEMES = {
    "student": {"accent": "#F472B6", "accent2": "#7DD3FC", "soft": "#FDF2F8", "name": "Student portal", "icon": "🎀"},
    "teacher": {"accent": "#14B8A6", "accent2": "#3B82F6", "soft": "#F0FDFA", "name": "Teacher portal", "icon": "🍎"},
    "admin": {"accent": "#6366F1", "accent2": "#64748B", "soft": "#EEF2FF", "name": "Admin portal", "icon": "🛡️"},
    None: {"accent": "#6C8CF5", "accent2": "#F58AB5", "soft": "#EEF2FF", "name": "Smart Student Performance", "icon": "🎓"},
}
TONES = {"good": "#3BB273", "warn": "#F4B942", "bad": "#E4572E", "info": "#3B82F6", "": "#94A3B8"}
RISK_TONE = {"Low": "good", "Moderate": "warn", "High": "bad", "Unknown": ""}


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def dark_mode() -> bool:
    return bool(st.session_state.get("dark_mode", False))


def accent() -> str:
    return THEMES.get(st.session_state.get("_role"), THEMES[None])["accent"]


def inject_theme(role: str | None) -> None:
    st.session_state["_role"] = role
    t = THEMES.get(role, THEMES[None])
    dark = dark_mode()
    bg = "linear-gradient(160deg,#0F172A 0%,#1E1B3A 100%)" if dark else f"linear-gradient(160deg,{t['soft']} 0%,#FFFFFF 60%)"
    fg, card, border, muted = ("#E5E7EB", "#1E293B", "#334155", "#94A3B8") if dark else ("#1F2937", "#FFFFFF", "#E5E7EB", "#6B7280")
    dark_css = """
    [data-testid="stDataFrame"], [data-testid="stDataEditor"] { filter: invert(0.92) hue-rotate(180deg); }
    .stTextInput input, .stNumberInput input, .stTextArea textarea, [data-baseweb="select"] > div, [data-baseweb="input"] {
        background:#0F172A !important; color:#E5E7EB !important; }
    [data-testid="stSidebar"] { background:#111827 !important; }
    """ if dark else ""
    st.markdown(f"""
    <style>
    :root {{ --accent:{t['accent']}; --accent2:{t['accent2']}; --fg:{fg}; --card:{card}; --border:{border}; --muted:{muted}; }}
    .stApp {{ background:{bg}; color:{fg}; }}
    .stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp p,.stApp label,.stApp li,.stApp span,.stApp div[data-testid="stMarkdownContainer"] {{ color:{fg}; }}
    [data-testid="stSidebar"] {{ background:{'#111827' if dark else t['soft']}; border-right:1px solid var(--border); }}
    .block-container {{ padding-top:1.4rem; max-width:1250px; }}
    h1 {{ font-weight:800; letter-spacing:-0.5px; }}
    .hero {{ background:linear-gradient(120deg,var(--accent),var(--accent2)); border-radius:20px; padding:20px 26px; margin-bottom:18px;
             box-shadow:0 10px 30px rgba(0,0,0,.10); }}
    .hero h1,.hero p,.hero span {{ color:#fff !important; margin:0; }}
    .hero p {{ opacity:.92; margin-top:4px; }}
    .card {{ background:var(--card); border:1px solid var(--border); border-radius:18px; padding:16px 18px; margin-bottom:12px;
             box-shadow:0 4px 18px rgba(0,0,0,.06); }}
    .metric {{ background:var(--card); border:1px solid var(--border); border-radius:18px; padding:14px 16px; height:100%;
              box-shadow:0 4px 18px rgba(0,0,0,.06); border-left:6px solid var(--accent); }}
    .metric .label {{ font-size:.78rem; color:var(--muted) !important; text-transform:uppercase; letter-spacing:.06em; }}
    .metric .value {{ font-size:1.7rem; font-weight:800; line-height:1.2; }}
    .metric .hint {{ font-size:.8rem; color:var(--muted) !important; }}
    .badge {{ display:inline-block; padding:2px 10px; border-radius:999px; font-size:.78rem; font-weight:600; color:#fff !important; margin-right:4px; }}
    .fb {{ border-radius:14px; padding:10px 14px; margin-bottom:8px; background:var(--card); border:1px solid var(--border); }}
    .stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{ border-radius:12px; font-weight:600; }}
    .stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {{ background:var(--accent); border:none; color:#fff; }}
    button[data-baseweb="tab"] {{ border-radius:10px 10px 0 0; }}
    @media (max-width: 768px) {{ .block-container {{ padding:.8rem .6rem; }} .metric .value {{ font-size:1.3rem; }} .hero {{ padding:14px 16px; }} }}
    {dark_css}
    </style>""", unsafe_allow_html=True)


@contextmanager
def db() -> Iterator[Any]:
    with db_session() as conn:
        yield conn


def header(title: str, subtitle: str = "", icon: str | None = None) -> None:
    role = st.session_state.get("_role")
    ic = icon or THEMES.get(role, THEMES[None])["icon"]
    st.markdown(f'<div class="hero"><h1>{esc(ic)} {esc(title)}</h1><p>{esc(subtitle)}</p></div>', unsafe_allow_html=True)


def badge(text: str, tone: str = "") -> str:
    return f'<span class="badge" style="background:{TONES.get(tone, TONES[""])}">{esc(text)}</span>'


def risk_badge(label: str) -> str:
    return badge(f"{label} risk" if label != "Unknown" else "No data", RISK_TONE.get(label, ""))


def metric_row(items: list[tuple[str, Any, str]] | list[tuple[str, Any, str, str]]) -> None:
    cols = st.columns(len(items))
    for col, item in zip(cols, items):
        label, value, hint = item[0], item[1], item[2]
        tone = item[3] if len(item) > 3 else ""
        border = f"border-left-color:{TONES[tone]};" if tone else ""
        col.markdown(f'<div class="metric" style="{border}"><div class="label">{esc(label)}</div><div class="value">{esc(value)}</div>'
                     f'<div class="hint">{esc(hint)}</div></div>', unsafe_allow_html=True)


def show_fig(fig: Any, key: str | None = None) -> None:
    st.plotly_chart(fig, width="stretch", key=key)


def show_df(df: pd.DataFrame, height: int | None = None, **kwargs: Any) -> None:
    if df is None or df.empty:
        empty_state("Nothing to show here yet.")
        return
    if height:
        kwargs["height"] = height
    st.dataframe(df, hide_index=True, width="stretch", **kwargs)


def empty_state(message: str, icon: str = "🗂️") -> None:
    st.markdown(f'<div class="card" style="text-align:center;color:var(--muted)">{esc(icon)}<br>{esc(message)}</div>', unsafe_allow_html=True)


def disclaimer(text: str) -> None:
    st.caption("ℹ️ " + text)


def ensure_ml() -> None:
    """Train models on first use if none exist (setup normally does this)."""
    from src.ml import models as M
    with db() as conn:
        if all(M.load_bundle(conn, t) is not None for t in M.TASKS):
            return
        with st.spinner("Preparing the prediction models for the first time (about a minute)..."):
            M.ensure_models(conn, created_by="system", quick=True)


def downloads(basename: str, tables: dict[str, pd.DataFrame] | None = None, markdown: str | None = None, user: AuthUser | None = None,
              key: str = "dl") -> None:
    """CSV / Excel / PDF download buttons (exports are audit-logged when clicked via a pre-render log)."""
    from src.reports import export as E
    tables = tables or {}
    cols = st.columns(3)
    first = next(iter(tables.values()), pd.DataFrame())
    if user is not None:
        with db() as conn:
            E.log_export(conn, user, basename, "prepared")
    cols[0].download_button("⬇️ CSV", E.to_csv_bytes(first), f"{basename}.csv", "text/csv", key=f"{key}_csv", width="stretch")
    cols[1].download_button("⬇️ Excel", E.to_xlsx_bytes(tables or {"data": first}), f"{basename}.xlsx",
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key=f"{key}_xlsx", width="stretch")
    try:
        pdf = E.to_pdf_bytes(basename.replace("_", " ").title(), markdown or "", tables)
        cols[2].download_button("⬇️ PDF", pdf, f"{basename}.pdf", "application/pdf", key=f"{key}_pdf", width="stretch")
    except Exception:
        cols[2].caption("PDF export unavailable")


def semester_picker(options: list[int], label: str = "Semester", key: str | None = None, default_latest: bool = True) -> int | None:
    if not options:
        return None
    opts = sorted(options)
    return st.selectbox(label, opts, index=len(opts) - 1 if default_latest else 0, format_func=lambda s: f"Semester {s}", key=key)


def toast_ok(msg: str) -> None:
    st.toast(msg, icon="✅")
