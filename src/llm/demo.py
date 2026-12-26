"""Rule-based answers used when no AI key is configured (or the AI service fails). Uses only the supplied facts."""
from __future__ import annotations

import re
from typing import Any

from src.llm import knowledge

CAVEAT = "\n\n*Forecasts are estimates from synthetic demo data, not guarantees.*"
POLICY_WORDS = ("credit", "curriculum", "syllabus", "course", "elective", "categor", "grade scale", "grading", "grade point", "calculat", "internal mark",
                "final exam", "template", "rule", "policy", "lab", "l-t-p", "prerequisite", "semester plan", "semester 1", "semester 2", "semester 3", "semester 4",
                "semester 5", "semester 6", "semester 7", "semester 8", "bcse", "bmat", "bphy", "bchy", "beee", "bece", "keyword", "how do i", "where can i", "what is the")


def rag_answer(passages: list) -> str:
    """Answer from retrieved knowledge-base passages (demo mode: shows the best passages with their sources)."""
    lines = ["### From the course knowledge base"]
    for i, p in enumerate(passages[:2], 1):
        lines.append(f"{p.text}\n\n*Source [{i}]: {p.title}*")
    return "\n\n".join(lines)


def _is_policy(q: str) -> bool:
    return any(w in q for w in POLICY_WORDS)


def _has(q: str, *words: str) -> bool:
    return any(w in q for w in words)


def _subject_lines(facts: dict[str, Any]) -> str:
    return "\n".join(f"- **{s['name']}**: {s['total']:.0f} marks (grade {s['grade']}), internal {s['internal_pct']:.0f}%"
                     + (f", attendance {s['attendance_pct']:.0f}%" if s.get("attendance_pct") is not None else "") for s in facts["subjects"])


def student_answer(question: str, f: dict[str, Any], passages: list | None = None) -> str:
    q = question.lower()
    passages = passages or []
    personal = bool(re.search(r"\b(my|i have|i earned|am i|do i|have i)\b", q))
    if _has(q, "credit") and personal and f.get("credit_progress"):
        lines = ["### Your graded credits by category"] + [f"- **{c['category']}**: {c['earned']:g} of {c['required']:g} earned, {c['remaining']:g} remaining" for c in f["credit_progress"]]
        return "\n".join(lines) + "\n\nSee *Curriculum & credits* for the full structure and semester plan."
    if passages and not personal and _is_policy(q):
        return rag_answer(passages)
    explain_q = _has(q, "explain", "what is", "what are", "how does", "how do", "meaning", "define", "difference")
    study = next((p for p in passages if p.source_type == "study"), None)
    if explain_q and study:
        return rag_answer([study]) + "\n\nWant a revision plan for this topic? Ask me for one."
    topic = knowledge.lookup(q) if explain_q else None
    if topic:
        return f"### {topic[0]}\n{topic[1]}\n\nWant a revision plan for this topic? Ask me for one."
    if _has(q, "revision", "plan", "schedule", "timetable", "study"):
        weak = f["weak_subjects"] or [{"name": s["name"], "reason": "keep revising"} for s in sorted(f["subjects"], key=lambda s: s["total"])[:3]]
        lines = ["### Suggested 7-day revision plan", "Priorities (weakest first):"]
        lines += [f"{i}. **{w['name']}** - {w['reason']}" for i, w in enumerate(weak, 1)]
        lines += ["", "- **Mon-Tue:** priority 1 - concepts, then 10 practice questions", "- **Wed:** priority 2 - concepts and past questions",
                  "- **Thu:** priority 3 (or priority 1 again) - practice under time limit", "- **Fri:** mixed quiz on all weak subjects",
                  "- **Sat:** review mistakes; ask your teacher about anything unclear", "- **Sun:** rest + a light 30-minute recap",
                  "", "The *Study planner* page can turn this into a tracked weekly schedule."]
        return "\n".join(lines)
    if _has(q, "weak", "improve", "priority", "priorities", "focus", "struggl"):
        if not f["weak_subjects"]:
            return "Good news: none of your subjects is currently flagged as weak. Keep revising regularly, especially your lowest-scoring subject.\n\n" + _subject_lines(f)
        lines = ["### Where to focus first"] + [f"- **{w['name']}**: {w['reason']}" for w in f["weak_subjects"]]
        lines.append("\nTip: study the weakest subject first each day when you are freshest, and review mistakes rather than rereading notes.")
        return "\n".join(lines)
    if _has(q, "attendance", "absent", "classes"):
        low = [s for s in f["subjects"] if s.get("attendance_pct") is not None and s["attendance_pct"] < f["thresholds"]["attendance_warning"]]
        if low:
            names = ", ".join(f"{s['name']} ({s['attendance_pct']:.0f}%)" for s in low)
            return (f"Your attendance is below the {f['thresholds']['attendance_warning']:.0f}% warning level in: {names}. "
                    "Try not to miss further classes, collect notes for missed sessions and speak to the subject teacher.")
        return f"Your attendance looks healthy (overall {f['attendance_pct']}%). Keep it above {f['thresholds']['attendance_warning']:.0f}%."
    if _has(q, "predict", "forecast", "next semester", "future", "risk", "will i"):
        fc = f.get("forecast")
        if not fc:
            return "I do not have a forecast for you yet."
        return (f"Based on your history, the model estimates a next-semester SGPA of about **{fc['next_sgpa']}** with a **{fc['risk']}** academic-risk "
                "indication. This is only an estimate - your effort in internal assessments and attendance can change the outcome." + CAVEAT)
    if _has(q, "cgpa", "sgpa", "gpa", "grade point"):
        trend = f["sgpa_history"]
        change = trend[-1]["sgpa"] - trend[-2]["sgpa"] if len(trend) > 1 else 0
        direction = "up" if change > 0 else "down" if change < 0 else "flat"
        return (f"Your CGPA is **{f['cgpa']}** and your latest SGPA is **{f['latest_sgpa']}** ({direction} {abs(change):.2f} from the previous semester). "
                "SGPA is the credit-weighted average of grade points in one semester; CGPA is the same average across all semesters so far.")
    if _has(q, "result", "marks", "report", "performance", "grade", "explain", "summary", "how am i"):
        best = max(f["subjects"], key=lambda s: s["total"])
        worst = min(f["subjects"], key=lambda s: s["total"])
        return (f"### Your semester {f['semester']} summary\nCGPA **{f['cgpa']}**, SGPA **{f['latest_sgpa']}**, status: **{f['risk_status']}** risk.\n\n{_subject_lines(f)}\n\n"
                f"Strongest: **{best['name']}** ({best['total']:.0f}). Needs most attention: **{worst['name']}** ({worst['total']:.0f}). "
                f"Feedback so far: {f['positive_feedback_count']} positive, {f['improvement_feedback_count']} improvement-related observations.")
    if _has(q, "hello", "hi", "hey", "help"):
        return ("Hi! I can explain your results, find weak subjects, build a revision plan, talk about attendance or your forecast, and explain "
                "topics like *regression*, *SQL joins* or *probability*. What would you like?")
    topic = knowledge.lookup(q)
    if topic:
        return f"### {topic[0]}\n{topic[1]}"
    if passages:
        return rag_answer(passages)
    return ("I am running in **demo mode** (no AI key configured), so I can help with: your results, weak subjects, a revision plan, attendance, "
            "your forecast, and a set of study topics (statistics, SQL, Python, networking, calculus). Try: *\"Explain my results\"* or *\"Make a revision plan\"*.")


def teacher_answer(question: str, c: dict[str, Any], passages: list | None = None) -> str:
    q = question.lower()
    passages = passages or []
    if passages and _is_policy(q) and not _has(q, "class", "section", "my students", "draft", "attention", "which subject"):
        return rag_answer(passages)
    if not c.get("subjects"):
        return rag_answer(passages) if passages else "There is no class data available for the selected scope."
    subs = c["subjects"]
    need = [s for s in subs if s["average"] < 60 or s["fail_rate_pct"] >= 15 or s["low_attendance_pct"] >= 30]
    summary = (f"### Class summary (semester {c['semester']}, section {c['section']})\n{c['students']} students. "
               f"Subject averages: " + ", ".join(f"{s['code']} {s['average']}" for s in subs) + ".")
    if _has(q, "attention", "support", "weak", "concern", "struggl", "which subject"):
        if not need:
            return summary + "\n\nNo subject crosses the attention thresholds (average < 60, fail rate >= 15% or >= 30% of students with low attendance)."
        lines = [f"- **{s['name']}**: average {s['average']}, fail rate {s['fail_rate_pct']}%, low attendance {s['low_attendance_pct']}% of students" for s in need]
        return "### Subjects needing additional attention\n" + "\n".join(lines) + "\n\nConsider revision sessions or targeted support; decisions remain with the teaching team."
    if _has(q, "risk", "predict", "forecast"):
        rc = c.get("predicted_risk_counts") or {}
        return (f"Predicted next-semester risk indication: " + ", ".join(f"{k}: {v}" for k, v in rc.items()) +
                ". Use the *Risk & predictions* page to review individual factors (SHAP) before any conversation with students." + CAVEAT)
    if _has(q, "draft", "report", "write"):
        lines = [f"# Class performance report - Semester {c['semester']} (Section {c['section']})", f"Students: {c['students']}", "", "## Subject performance"]
        lines += [f"- {s['name']}: average {s['average']} (range {s['lowest']:.0f}-{s['highest']:.0f}), fail rate {s['fail_rate_pct']}%" for s in subs]
        lines += ["", "## Grade distribution", ", ".join(f"{k}: {v}" for k, v in c["grade_distribution"].items()), "",
                  "## Observations", *( [f"- {s['name']} needs additional attention." for s in need] or ["- No subject crossed the attention thresholds."]),
                  "", "*Draft generated automatically from recorded data; please review before sharing.*"]
        return "\n".join(lines)
    if _has(q, "explain", "analytics", "distribution", "grade"):
        return summary + f"\n\nGrade distribution: {c['grade_distribution']}. A wide gap between the highest and lowest marks suggests a mixed-ability group; compare subjects on the Analytics page."
    if passages:
        return rag_answer(passages)
    return summary + "\n\nAsk me about: subjects needing attention, predicted risk, or a draft class report."
