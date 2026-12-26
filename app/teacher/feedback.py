"""Teacher: permanent feedback with predefined keywords; history and feedback from other teachers."""
from __future__ import annotations

import streamlit as st

from app import auth, components, ui
from src.authentication import access
from src.authentication.access import AccessDeniedError
from src.services import academics
from src.services import feedback as fbs

user = auth.require_role("teacher")
ui.header("Feedback management", "Record observations with keywords - they are saved permanently and shown to the student")
tab1, tab2, tab3 = st.tabs(["Give feedback", "My feedback history", "Student feedback (all teachers)"])
with ui.db() as conn:
    students = academics.cohort_students(conn, user)
    keywords = fbs.list_keywords(conn)
if students.empty:
    ui.empty_state("No students are assigned to you.")
    st.stop()
names = students.set_index("student_id")["full_name"].to_dict()

with tab1:
    sid = st.selectbox("Student", list(names), format_func=lambda i: f"{i} - {names[i]}", key="fb_student")
    with ui.db() as conn:
        subs = conn.execute(
            "SELECT DISTINCT s.subject_id, s.subject_name, s.semester_id FROM teaching_assignments ta JOIN subjects s USING(subject_id) "
            "JOIN students st ON st.section=ta.section JOIN enrollments e ON e.student_id=st.student_id AND e.subject_id=ta.subject_id "
            "WHERE ta.teacher_id=? AND st.student_id=? ORDER BY s.semester_id DESC, s.subject_name", (user.teacher_id, sid)).fetchall()
    if not subs:
        ui.empty_state("You do not teach this student.")
    else:
        smap = {r["subject_id"]: f"{r['subject_name']} (Semester {r['semester_id']})" for r in subs}
        subject_id = st.selectbox("Subject", list(smap), format_func=lambda k: smap[k])
        improve = keywords[keywords["category"] == "observation"]
        positive = keywords[keywords["category"] == "positive"]
        c1, c2 = st.columns(2)
        sel_neg = c1.multiselect("Improvement-related observations", improve["keyword_id"].tolist(), format_func=lambda k: improve.set_index("keyword_id").loc[k, "keyword"])
        sel_pos = c2.multiselect("Positive observations", positive["keyword_id"].tolist(), format_func=lambda k: positive.set_index("keyword_id").loc[k, "keyword"])
        comment = st.text_area("Optional comment", max_chars=500, placeholder="Add context (optional) - keep it factual and respectful.")
        st.caption("Feedback is a documented observation, not a disciplinary judgement. Date and time are recorded automatically.")
        if st.button("Submit feedback", type="primary"):
            try:
                with ui.db() as conn:
                    fbs.submit_feedback(conn, user, sid, subject_id, sel_neg + sel_pos, comment)
                ui.toast_ok("Feedback saved")
            except fbs.DuplicateFeedbackError as exc:
                st.warning(str(exc))
            except (fbs.FeedbackError, AccessDeniedError) as exc:
                st.error(str(exc))
with tab2:
    with ui.db() as conn:
        mine = fbs.my_submitted_feedback(conn, user)
    ui.show_df(mine.rename(columns={"created_at": "Date/time", "student_id": "ID", "full_name": "Student", "subject_name": "Subject", "comment": "Comment",
                                    "observations": "Observations", "status": "Status"}).drop(columns=["feedback_id"]), height=420)
with tab3:
    pick = st.selectbox("Student", list(names), format_func=lambda i: f"{i} - {names[i]}", key="fb_view")
    with ui.db() as conn:
        fb = academics.feedback(conn, user, pick)
    if fb.empty:
        ui.empty_state("No feedback recorded for this student.", "💬")
    for r in fb.itertuples():
        tone = "good" if r.positive_count and not r.improvement_count else "warn" if r.improvement_count and not r.positive_count else "info"
        st.markdown(f"<div class='fb'>{ui.badge(r.feedback_date + ' ' + r.feedback_time, tone)} <b>{ui.esc(r.subject_name)}</b> · {ui.esc(r.teacher_name)}"
                    f"<br>{ui.esc(r.observations or '')}{'<br><i>' + ui.esc(r.comment) + '</i>' if r.comment else ''}</div>", unsafe_allow_html=True)
