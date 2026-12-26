"""Reusable UI blocks shared by teacher/admin pages."""
from __future__ import annotations

import streamlit as st

from app import ui
from src.analytics import charts
from src.authentication.service import AuthUser
from src.ml import explain, predict
from src.services import academics
from src.services import settings as cfg


def student_detail(user: AuthUser, student_id: str, key: str = "sd") -> None:
    """Authorised academic view of one student (all enforcement happens in the services)."""
    dark = ui.dark_mode()
    with ui.db() as conn:
        prof = academics.student_profile(conn, user, student_id)
        sems = academics.semester_results(conn, user, student_id)
        res = academics.subject_results(conn, user, student_id)
        warn = cfg.attendance_thresholds(conn)[0]
    st.markdown(f"### {ui.esc(prof['full_name'])} · {ui.esc(prof['roll_number'])}")
    st.caption(f"{prof['student_id']} · {prof['branch']} · {prof['department']} · Section {prof['section']} · Semester {prof['current_semester']}")
    att = prof["latest_attendance_pct"]
    ui.metric_row([("CGPA", f"{prof['cgpa']:.2f}" if prof["cgpa"] is not None else "n/a", ""), ("Latest SGPA", f"{prof['latest_sgpa']:.2f}" if prof["latest_sgpa"] is not None else "n/a", ""),
                   ("Attendance", f"{att:.1f}%" if att is not None else "n/a", "", "good" if att and att >= warn else "bad"),
                   ("Risk status", prof["risk_status"], "by SGPA thresholds", ui.RISK_TONE.get(prof["risk_status"], ""))])
    t1, t2, t3, t4, t5 = st.tabs(["Marks", "Progress", "Attendance", "Feedback (all teachers)", "Predictions"])
    with t1:
        if res.empty:
            ui.empty_state("No results.")
        else:
            sem = ui.semester_picker(sorted(res["semester_id"].unique().tolist()), key=f"{key}_sem")
            ui.show_df(res[res["semester_id"] == sem][["subject_code", "subject_name", "internal_total", "final_exam_marks", "total_marks", "grade", "grade_point"]]
                       .rename(columns={"subject_code": "Code", "subject_name": "Subject", "internal_total": "Internal (/60)", "final_exam_marks": "Final (/100)",
                                        "total_marks": "Total", "grade": "Grade", "grade_point": "GP"}))
    with t2:
        ui.show_fig(charts.cgpa_progression(sems, dark), key=f"{key}_prog")
    with t3:
        with ui.db() as conn:
            att_df = academics.attendance(conn, user, student_id)
        if att_df.empty:
            ui.empty_state("No attendance.")
        else:
            sem = ui.semester_picker(sorted(att_df["semester_id"].unique().tolist()), key=f"{key}_asem")
            ui.show_df(att_df[att_df["semester_id"] == sem][["subject_code", "subject_name", "classes_held", "classes_attended", "attendance_pct"]])
    with t4:
        with ui.db() as conn:
            fb = academics.feedback(conn, user, student_id)
        if fb.empty:
            ui.empty_state("No feedback recorded.", "💬")
        for r in fb.itertuples():
            tone = "good" if r.positive_count and not r.improvement_count else "warn" if r.improvement_count and not r.positive_count else "info"
            st.markdown(f"<div class='fb'>{ui.badge(r.feedback_date + ' ' + r.feedback_time, tone)} <b>{ui.esc(r.subject_name)}</b> · {ui.esc(r.teacher_name)}"
                        f"<br>{ui.esc(r.observations or '')}{'<br><i>' + ui.esc(r.comment) + '</i>' if r.comment else ''}</div>", unsafe_allow_html=True)
        ui.disclaimer("Feedback entries are documented observations from teachers, not automatic judgements.")
    with t5:
        ui.ensure_ml()
        with ui.db() as conn:
            out = predict.next_semester_outlook(conn, user, student_id, save=True, explain=True)
        prediction_block(out, dark, key)


def prediction_block(out: dict, dark: bool, key: str) -> None:
    if not out.get("available"):
        ui.empty_state(out.get("reason", "No prediction available."))
        return
    ui.metric_row([("Estimated next SGPA", f"{out['predicted_next_sgpa']:.2f}", f"latest {out['latest_sgpa']:.2f}"),
                   ("Risk indication", out["risk_label"], "estimate, not a verdict", ui.RISK_TONE[out["risk_label"]]),
                   ("P(high risk)", f"{out['probabilities'].get('High', 0):.0%}", "")])
    c1, c2 = st.columns(2)
    with c1:
        ui.show_fig(charts.contributions_chart(out["explanation_risk"]["contributions"], dark, "Factors behind the high-risk probability"), key=f"{key}_pr_risk")
    with c2:
        ui.show_fig(charts.contributions_chart(out["explanation_sgpa"]["contributions"], dark, "Factors behind the SGPA estimate"), key=f"{key}_pr_sgpa")
    for line in explain.plain_language(out["explanation_sgpa"]):
        st.write("• " + line)
    st.caption(f"Explanation method: {out['explanation_risk']['method']}. Models: {out['algorithms']['risk']} (risk), {out['algorithms']['next_sgpa']} (SGPA).")
    ui.disclaimer(out["disclaimer"])


def render_sources(sources: list[dict]) -> None:
    """Show the knowledge-base passages an answer was based on (RAG citations)."""
    if not sources:
        return
    with st.expander(f"📚 Sources from the knowledge base ({len(sources)})"):
        for s in sources:
            st.markdown(f"**[{s['n']}] {ui.esc(s['title'])}** · {ui.esc(s['type'])} · relevance {s['score']:.2f}")
            st.caption(s["text"][:500] + ("..." if len(s["text"]) > 500 else ""))


def section_options(user: AuthUser) -> list[str]:
    with ui.db() as conn:
        df = academics.cohort_students(conn, user)
    return ["All"] + sorted(df["section"].dropna().unique().tolist()) if not df.empty else ["All"]
