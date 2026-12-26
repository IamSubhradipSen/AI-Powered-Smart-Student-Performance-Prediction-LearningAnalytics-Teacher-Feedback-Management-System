"""The six agents. Each is a short, deterministic workflow over registered tools (no unlimited autonomy)."""
from __future__ import annotations

from typing import Any

import pandas as pd

from src.agents.framework import AgentResult, AgentSpec, ToolBox, register
from src.services import settings as cfg

DISCLAIMER = "\n\n*Generated from recorded data and estimates; a person must review it before acting on it.*"


def _fmt(v: Any, nd: int = 1) -> str:
    return "n/a" if v is None or (isinstance(v, float) and pd.isna(v)) else f"{v:.{nd}f}"


# 1 ----------------------------------------------------------------------------------------------
def academic_analysis(tb: ToolBox, inp: dict[str, Any]) -> AgentResult:
    sid = inp["student_id"]
    prof = tb.call("get_profile", student_id=sid)
    sem = inp.get("semester_id") or prof["latest_result_semester"]
    res = tb.call("get_results", student_id=sid, semester_id=sem)
    att = tb.call("get_attendance", student_id=sid, semester_id=sem)
    fb = tb.call("get_feedback", student_id=sid)
    fc = tb.call("get_forecast", student_id=sid)
    if res.empty:
        return AgentResult("academic_analysis", "No results are recorded for this student yet.")
    best, worst = res.loc[res["total_marks"].idxmax()], res.loc[res["total_marks"].idxmin()]
    lines = [f"### Academic analysis - semester {sem}", f"CGPA **{_fmt(prof['cgpa'], 2)}**, SGPA **{_fmt(prof['latest_sgpa'], 2)}**, status **{prof['risk_status']}** risk "
             f"(defined by SGPA thresholds), average attendance **{_fmt(prof['latest_attendance_pct'])}%**.", "",
             f"**Strongest:** {best['subject_name']} ({best['total_marks']:.0f}, grade {best['grade']}).  **Weakest:** {worst['subject_name']} ({worst['total_marks']:.0f}, grade {worst['grade']})."]
    low = att[att["attendance_pct"] < cfg.attendance_thresholds(tb.conn)[0]]
    if not low.empty:
        lines.append("**Attendance concerns:** " + ", ".join(f"{r.subject_name} ({r.attendance_pct:.0f}%)" for r in low.itertuples()) + ".")
    if not fb.empty:
        lines.append(f"**Feedback:** {int(fb['positive_count'].sum())} positive and {int(fb['improvement_count'].sum())} improvement-related observations on record.")
    if fc.get("available"):
        lines.append(f"**Outlook (estimate):** next-semester SGPA about {fc['predicted_next_sgpa']} with a {fc['risk_label']} risk indication.")
    return AgentResult("academic_analysis", "\n\n".join(lines) + DISCLAIMER, tables={"Subject results": res})


# 2 ----------------------------------------------------------------------------------------------
def study_planning(tb: ToolBox, inp: dict[str, Any]) -> AgentResult:
    sid = inp["student_id"]
    weak = tb.call("get_weak_subjects", student_id=sid, semester_id=inp.get("semester_id"))
    if weak.empty:
        return AgentResult("study_planning", "There is not enough data to build a plan yet.")
    tasks = tb.call("build_plan", weak_df=weak, weekly_hours=float(inp.get("weekly_hours", 14)))
    from src.recommendations.study_plan import DAYS
    plan = pd.DataFrame(tasks)
    plan["day"] = plan["day_of_week"].map(lambda d: DAYS[int(d)])
    top = weak.head(3)
    lines = ["### Personalised weekly study plan", "Priority subjects (weakness score uses marks, internal % and attendance):"]
    lines += [f"{i}. **{r.subject_name}** - {r.reason}" for i, r in enumerate(top.itertuples(), 1)]
    lines.append(f"\nTotal planned time: **{plan['hours'].sum():.1f} hours** over 7 days. Tick tasks off in the Study planner as you complete them.")
    return AgentResult("study_planning", "\n".join(lines) + DISCLAIMER, tables={"Weekly plan": plan[["day", "subject_name", "task", "hours"]], "Weak subjects": weak},
                       extra={"tasks": tasks})


# 3 ----------------------------------------------------------------------------------------------
def attendance_monitoring(tb: ToolBox, inp: dict[str, Any]) -> AgentResult:
    warn, crit = cfg.attendance_thresholds(tb.conn)
    if inp.get("student_id"):
        sid = inp["student_id"]
        sem = inp.get("semester_id") or tb.call("get_profile", student_id=sid)["latest_result_semester"]
        att = tb.call("get_attendance", student_id=sid, semester_id=sem)
        trend = tb.call("get_attendance_trend", student_id=sid, semester_id=sem)
        alerts = []
        for r in att.itertuples():
            if r.attendance_pct < crit:
                alerts.append(f"CRITICAL: {r.subject_name} at {r.attendance_pct:.0f}% (below {crit:.0f}%)")
            elif r.attendance_pct < warn:
                alerts.append(f"Warning: {r.subject_name} at {r.attendance_pct:.0f}% (below {warn:.0f}%)")
        if not trend.empty:
            for code, g in trend.groupby("subject_code"):
                g = g.sort_values("month_index")
                if len(g) >= 3 and g["attendance_pct"].iloc[-1] <= g["attendance_pct"].iloc[0] - 8:
                    alerts.append(f"Downward trend in {code}: {g['attendance_pct'].iloc[0]:.0f}% -> {g['attendance_pct'].iloc[-1]:.0f}%")
        text = "### Attendance monitoring\n" + ("\n".join(f"- {a}" for a in alerts) if alerts else f"No alerts: all subjects are at or above {warn:.0f}%.")
        return AgentResult("attendance_monitoring", text + DISCLAIMER, tables={"Attendance": att})
    res = tb.call("get_cohort_results", section=inp.get("section"), semester_id=inp.get("semester_id"))
    if res.empty:
        return AgentResult("attendance_monitoring", "No attendance data in scope.")
    sem = int(res["semester_id"].max())
    res = res[res["semester_id"] == sem]
    per = res.groupby(["student_id", "full_name", "section"]).agg(avg_attendance=("attendance_pct", "mean"),
                                                                    low_subjects=("attendance_pct", lambda s: int((s < warn).sum())),
                                                                    critical_subjects=("attendance_pct", lambda s: int((s < crit).sum()))).reset_index()
    flagged = per[(per["critical_subjects"] >= 1) | (per["low_subjects"] >= 2)].sort_values("avg_attendance")
    for r in flagged.head(int(inp.get("top_n", 5))).itertuples():
        tb.call("propose_action", student_id=r.student_id, proposal_type="attendance_follow_up",
                description=f"Average attendance {r.avg_attendance:.0f}% with {r.low_subjects} subject(s) below {warn:.0f}%; consider a follow-up conversation.")
    text = (f"### Attendance overview - semester {sem}\n{len(flagged)} of {len(per)} students have a critical subject or two or more subjects below {warn:.0f}%. "
            "Proposed follow-ups (top cases) are waiting for your approval in the *Agent approvals* page." + DISCLAIMER)
    return AgentResult("attendance_monitoring", text, tables={"Students flagged": flagged})


# 4 ----------------------------------------------------------------------------------------------
def teacher_support(tb: ToolBox, inp: dict[str, Any]) -> AgentResult:
    res = tb.call("get_cohort_results", section=inp.get("section"), semester_id=inp.get("semester_id"))
    if res.empty:
        return AgentResult("teacher_support", "No data in scope.")
    sem = int(res["semester_id"].max()) if inp.get("semester_id") is None else inp["semester_id"]
    res = res[res["semester_id"] == sem]
    warn = cfg.attendance_thresholds(tb.conn)[0]
    subj = res.groupby(["subject_code", "subject_name"]).agg(students=("student_id", "nunique"), average=("total_marks", "mean"), highest=("total_marks", "max"),
                                                              lowest=("total_marks", "min"), fail_rate=("grade", lambda s: (s == "F").mean() * 100),
                                                              low_attendance=("attendance_pct", lambda s: (s < warn).mean() * 100)).round(1).reset_index()
    need = subj[(subj["average"] < 60) | (subj["fail_rate"] >= 15) | (subj["low_attendance"] >= 30)]
    sec = inp.get("section") or "All"
    lines = [f"### Class summary - semester {sem}, section {sec}", f"{res['student_id'].nunique()} students; overall average **{res['total_marks'].mean():.1f}**.", ""]
    lines += [f"- {r.subject_name}: average {r.average}, range {r.lowest:.0f}-{r.highest:.0f}, fail rate {r.fail_rate}%" for r in subj.itertuples()]
    lines += ["", "**Subjects needing additional attention:** " + (", ".join(need["subject_name"]) if not need.empty else "none by the configured thresholds.")]
    lines += ["", "**Draft report note:** performance is summarised from recorded marks; please add your own observations before sharing."]
    return AgentResult("teacher_support", "\n".join(lines) + DISCLAIMER, tables={"Subject performance": subj, "Needs attention": need})


# 5 ----------------------------------------------------------------------------------------------
def risk_analysis(tb: ToolBox, inp: dict[str, Any]) -> AgentResult:
    out = tb.call("get_cohort_outlook", section=inp.get("section"))
    if out.empty:
        return AgentResult("risk_analysis", "No students in scope.")
    warn = cfg.attendance_thresholds(tb.conn)[0]
    out = out.copy()

    def reasons(r: pd.Series) -> str:
        why = []
        if r["att_mean"] < warn:
            why.append(f"attendance {r['att_mean']:.0f}%")
        if r["internal_pct"] < 55:
            why.append(f"internal marks {r['internal_pct']:.0f}%")
        if r["fail_cum"] > 0:
            why.append(f"{int(r['fail_cum'])} failed subject(s) so far")
        if r["predicted_next_sgpa"] < r["latest_sgpa"] - 0.3:
            why.append("forecast lower than latest SGPA")
        return "; ".join(why) or "model estimate based on overall history"

    out["reasons"] = out.apply(reasons, axis=1)
    top = out[out["risk_label"].isin(["High"])].head(int(inp.get("top_n", 5)))
    for r in top.itertuples():
        tb.call("propose_action", student_id=r.student_id, proposal_type="extra_support",
                description=f"Estimated high risk next semester (probability {r.p_high:.0%}). Reasons: {r.reasons}. Suggest a supportive conversation.")
    counts = out["risk_label"].value_counts().to_dict()
    text = (f"### Academic risk analysis\nEstimated risk indications: " + ", ".join(f"{k}: {v}" for k, v in counts.items()) +
            ". These are estimates to help prioritise support, not judgements about students. Proposals for the top cases are pending your approval." + DISCLAIMER)
    return AgentResult("risk_analysis", text, tables={"Students by estimated risk": out[["student_id", "full_name", "section", "latest_sgpa", "predicted_next_sgpa", "risk_label", "p_high", "reasons"]]})


# 6 ----------------------------------------------------------------------------------------------
def report_generation(tb: ToolBox, inp: dict[str, Any]) -> AgentResult:
    if inp.get("scope", "student") == "student":
        sid = inp["student_id"]
        a = academic_analysis(tb, {"student_id": sid, "semester_id": inp.get("semester_id")})
        sem = inp.get("semester_id")
        weak = tb.call("get_weak_subjects", student_id=sid, semester_id=sem)
        parts = [a.summary.replace(DISCLAIMER, "")]
        if not weak.empty:
            parts.append("### Suggested focus areas\n" + "\n".join(f"- {r.subject_name}: {r.reason}" for r in weak.head(3).itertuples()))
        return AgentResult("report_generation", "# Student performance report\n\n" + "\n\n".join(parts) + DISCLAIMER, tables=a.tables)
    t = teacher_support(tb, inp)
    return AgentResult("report_generation", "# Class performance report\n\n" + t.summary, tables=t.tables)


for _spec in (
    AgentSpec("academic_analysis", "Academic Analysis Agent", "Summarises a student's results, attendance, feedback and outlook.", {"student", "teacher", "admin"}, academic_analysis),
    AgentSpec("study_planning", "Study Planning Agent", "Builds a personalised weekly study plan from weak subjects.", {"student", "teacher", "admin"}, study_planning),
    AgentSpec("attendance_monitoring", "Attendance Monitoring Agent", "Finds attendance alerts and downward trends.", {"student", "teacher", "admin"}, attendance_monitoring),
    AgentSpec("teacher_support", "Teacher Support Agent", "Summarises class performance and subjects needing attention.", {"teacher", "admin"}, teacher_support),
    AgentSpec("risk_analysis", "Academic Risk Analysis Agent", "Ranks students who may benefit from support (estimates only).", {"teacher", "admin"}, risk_analysis),
    AgentSpec("report_generation", "Report Generation Agent", "Drafts a student or class performance report.", {"student", "teacher", "admin"}, report_generation),
):
    register(_spec)
