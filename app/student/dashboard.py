"""Student overview dashboard."""
from __future__ import annotations

import streamlit as st

from app import auth, ui
from src.analytics import charts
from src.ml import predict
from src.services import academics
from src.services import settings as cfg

user = auth.require_role("student")
sid = user.student_id
ui.ensure_ml()
dark = ui.dark_mode()

with ui.db() as conn:
    prof = academics.student_profile(conn, user, sid)
    sems = academics.semester_results(conn, user, sid)
    latest = prof["latest_result_semester"]
    res = academics.subject_results(conn, user, sid, latest)
    fb = academics.feedback(conn, user, sid).head(4)
    warn = cfg.attendance_thresholds(conn)[0]
    try:
        outlook = predict.next_semester_outlook(conn, user, sid, save=True, explain=False)
        cluster = predict.student_cluster(conn, user, sid)
    except Exception:
        outlook, cluster = {"available": False}, None

ui.header(f"Hello, {prof['full_name'].split()[0]}!", f"{prof['roll_number']} · {prof['branch']} · {prof['department']} · Section {prof['section']} · Semester {prof['current_semester']}")
att = prof["latest_attendance_pct"]
metric_row = ui.metric_row
metric_row([
    ("CGPA", f"{prof['cgpa']:.2f}", "all semesters"),
    ("Latest SGPA", f"{prof['latest_sgpa']:.2f}", f"semester {latest}"),
    ("Attendance", f"{att:.1f}%" if att is not None else "n/a", "warning below %d%%" % warn, "good" if att and att >= warn else "bad"),
    ("Risk status", prof["risk_status"], "based on SGPA thresholds", ui.RISK_TONE.get(prof["risk_status"], "")),
])
st.write("")
c1, c2 = st.columns([3, 2])
with c1:
    ui.show_fig(charts.cgpa_progression(sems, dark), key="d_prog")
with c2:
    st.markdown("#### Next-semester outlook")
    if outlook.get("available"):
        st.markdown(f"<div class='card'><div class='label'>Estimated SGPA</div><div style='font-size:2rem;font-weight:800'>{outlook['predicted_next_sgpa']:.2f}</div>"
                    f"{ui.risk_badge(outlook['risk_label'])}"
                    f"<p style='margin-top:8px'>{ui.esc(cluster['name']) if cluster else ''}</p></div>", unsafe_allow_html=True)
        ui.disclaimer("Estimate from synthetic demo data - not a guarantee. See *Progress & predictions* for the reasons.")
    else:
        ui.empty_state("Forecast not available yet.")
st.markdown(f"#### Semester {latest} subjects")
if not res.empty:
    import plotly.express as px
    fig = px.bar(res, x="subject_code", y="total_marks", color="grade", text="total_marks", hover_name="subject_name", color_discrete_sequence=charts.PALETTE)
    fig.update_layout(xaxis_title="", yaxis_title="Total marks", yaxis_range=[0, 105])
    ui.show_fig(charts.style(fig, dark, 330), key="d_sub")
st.markdown("#### Recent teacher feedback")
if fb.empty:
    ui.empty_state("No feedback recorded yet.", "💬")
for r in fb.itertuples():
    tone = "good" if r.positive_count and not r.improvement_count else "warn" if r.improvement_count else ""
    st.markdown(f"<div class='fb'>{ui.badge(r.feedback_date + ' ' + r.feedback_time, tone)} <b>{ui.esc(r.subject_name)}</b> · {ui.esc(r.teacher_name)}"
                f"<br>{ui.esc(r.observations or '')}<br><i>{ui.esc(r.comment or '')}</i></div>", unsafe_allow_html=True)
