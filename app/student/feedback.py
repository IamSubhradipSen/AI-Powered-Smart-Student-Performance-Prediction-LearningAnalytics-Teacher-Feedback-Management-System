"""Student: all teacher feedback, filterable by subject and date."""
from __future__ import annotations

from datetime import date

import streamlit as st

from app import auth, ui
from src.services import academics

user = auth.require_role("student")
sid = user.student_id
ui.header("Teacher feedback", "Observations recorded by your teachers - they are documented notes, not disciplinary judgements")

with ui.db() as conn:
    subs = academics.student_subjects(conn, user, sid)
    allfb = academics.feedback(conn, user, sid)
if allfb.empty:
    ui.empty_state("No feedback recorded yet.", "💬")
    st.stop()
c1, c2, c3 = st.columns([2, 1, 1])
subject_names = {r.subject_id: f"{r.subject_name} (Sem {r.semester_id})" for r in subs.itertuples()}
chosen = c1.selectbox("Subject", ["All subjects"] + list(subject_names), format_func=lambda k: k if k == "All subjects" else subject_names[k])
dmin, dmax = allfb["feedback_date"].min(), allfb["feedback_date"].max()
d_from = c2.date_input("From", date.fromisoformat(dmin), key="fb_from")
d_to = c3.date_input("To", date.fromisoformat(dmax), key="fb_to")
with ui.db() as conn:
    fb = academics.feedback(conn, user, sid, None if chosen == "All subjects" else chosen, d_from.isoformat(), d_to.isoformat())
ui.metric_row([("Entries", len(fb), "in this filter"), ("Positive observations", int(fb["positive_count"].sum()) if not fb.empty else 0, "", "good"),
               ("Improvement-related", int(fb["improvement_count"].sum()) if not fb.empty else 0, "areas to work on", "warn")])
st.write("")
if fb.empty:
    ui.empty_state("No feedback matches these filters.")
for r in fb.itertuples():
    tone = "good" if r.positive_count and not r.improvement_count else "warn" if r.improvement_count and not r.positive_count else "info"
    st.markdown(f"<div class='fb'>{ui.badge(r.feedback_date + ' · ' + r.feedback_time, tone)} <b>{ui.esc(r.subject_name)}</b> · Semester {r.semester_id} · "
                f"{ui.esc(r.teacher_name)} ({ui.esc(r.teacher_id)})<br>{ui.esc(r.observations or '')}"
                f"{'<br><i>' + ui.esc(r.comment) + '</i>' if r.comment else ''}</div>", unsafe_allow_html=True)
