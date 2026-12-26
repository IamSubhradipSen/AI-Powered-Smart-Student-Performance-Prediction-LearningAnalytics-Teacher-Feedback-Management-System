"""Built-in knowledge-base documents, generated from the database and project docs.

Only NON-personal reference material is indexed: curriculum, academic rules, study topics and app help.
Student marks, attendance, names and feedback are never added to the knowledge base.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from src.database.connection import PROJECT_ROOT
from src.llm.knowledge import TOPICS
from src.services import settings as cfg

Doc = tuple[str, str, str, str]  # (title, source_type, audience, content)


def curriculum_docs(conn: sqlite3.Connection) -> list[Doc]:
    docs: list[Doc] = []
    cats = conn.execute("SELECT category, description, credits_required, max_credits, graded FROM curriculum_categories ORDER BY display_order").fetchall()
    lines = ["Curriculum credit structure of the B.Tech Data Science programme (162 credits in total). Each category has a minimum required and a maximum credit limit."]
    for c in cats:
        lines.append(f"{c['category']} - {c['description']}: minimum {c['credits_required']:g} credits, maximum {c['max_credits']:g} credits"
                     + ("" if c["graded"] else " (non-graded, carries no marks and is not part of SGPA or CGPA)") + ".")
    docs.append(("Curriculum credit limits per category", "curriculum", "all", "\n".join(lines)))
    sem = {r[0]: r[1] for r in conn.execute("SELECT semester_id, semester_name FROM semesters")}
    rows = conn.execute("SELECT subject_code, subject_name, semester_id, credits, category, course_type, ltpj FROM subjects ORDER BY semester_id, subject_code").fetchall()
    by_sem: dict[int, list] = {}
    for r in rows:
        by_sem.setdefault(r["semester_id"], []).append(r)
    for s, subs in by_sem.items():
        total = sum(r["credits"] for r in subs)
        body = [f"{sem.get(s, f'Semester {s}')} of the semester plan has {len(subs)} courses and {total:g} credits."]
        body += [f"{r['subject_code']} {r['subject_name']} ({r['category']}, {r['course_type']}, {r['credits']:g} credits)." for r in subs]
        docs.append((f"Semester {s} course plan", "curriculum", "all", "\n".join(body)))
    codes = {r["subject_code"]: r for r in rows}
    for r in rows:
        extra = []
        pair = r["subject_code"][:-1] + ("P" if r["subject_code"].endswith("L") else "L") if r["subject_code"][-1] in "LP" else None
        if pair and pair in codes:
            extra.append(f"Related {'lab' if pair.endswith('P') else 'theory'} course: {pair} {codes[pair]['subject_name']} (Semester {codes[pair]['semester_id']}).")
        text = (f"{r['subject_code']} {r['subject_name']}. Category {r['category']}. Course type {r['course_type']}. L-T-P-J hours {r['ltpj']}. "
                f"Credits {r['credits']:g}. Planned in semester {r['semester_id']}. " + " ".join(extra))
        docs.append((f"Course {r['subject_code']} - {r['subject_name']}", "curriculum", "all", text))
    pool = conn.execute("SELECT category, course_code, title, credits FROM curriculum_courses WHERE status='elective_pool' ORDER BY category, course_code").fetchall()
    by_cat: dict[str, list] = {}
    for p in pool:
        by_cat.setdefault(p["category"], []).append(f"{p['course_code']} {p['title']} ({p['credits']:g} credits)")
    names = {c["category"]: c["description"] for c in cats}
    for cat, items in by_cat.items():
        for i in range(0, len(items), 12):
            docs.append((f"Elective pool: {names.get(cat, cat)}" + (f" (part {i // 12 + 1})" if len(items) > 12 else ""), "curriculum", "all",
                         f"Courses available in the {names.get(cat, cat)} ({cat}) pool that are not in the current semester plan: " + "; ".join(items[i:i + 12]) + "."))
    ng = conn.execute("SELECT course_code, title, credits FROM curriculum_courses WHERE category='NGCR' ORDER BY course_code").fetchall()
    docs.append(("Non-graded core requirements (NGCR)", "curriculum", "all", "Non-graded core requirements total 11 credits and are not part of SGPA or CGPA: " +
                 "; ".join(f"{r['course_code']} {r['title']} ({r['credits']:g})" for r in ng) + "."))
    return docs


def policy_docs(conn: sqlite3.Connection) -> list[Doc]:
    hi, mo = cfg.risk_thresholds(conn)
    warn, crit = cfg.attendance_thresholds(conn)
    scale = cfg.load_grade_scale(conn)
    grades = "; ".join(f"grade {g.grade} for marks of {g.min_marks:g} or more = {g.grade_point:g} grade points" + ("" if g.is_pass else " (fail)") for g in scale)
    tmpl = conn.execute("SELECT template_id, description FROM assessment_templates ORDER BY template_id").fetchall()
    return [
        ("Marks structure and grading", "policy", "all",
         "Each course has 100 marks. Internal assessment is 60 marks: Internal Test 1 is 15 marks, Internal Test 2 is 15 marks and the remaining 30 marks come from an assessment template. "
         "The final exam is taken out of 100 and scaled to 40 marks. Total marks = internal (60) + final exam scaled to 40. Grade scale (editable by the administrator): " + grades + "."),
        ("Assessment templates A, B and C", "policy", "all",
         "The 30 coursework marks follow one of three templates. " + " ".join(f"Template {t['template_id']}: {t['description']}." for t in tmpl) +
         " Each template has three components of 10 marks each."),
        ("SGPA and CGPA calculation", "policy", "all",
         "SGPA is the credit-weighted average of grade points in one semester: sum of (grade point x credits) divided by total credits. CGPA is the same credit-weighted average over all semesters up to the current one. "
         "Credits are earned for passed courses only (a failed F grade earns no credits). Non-graded requirements are excluded."),
        ("Attendance rules and warnings", "policy", "all",
         f"Attendance below {warn:g} percent shows a warning and below {crit:g} percent is critical. Attendance is tracked per course and as a semester total; "
         "the attendance page also shows a monthly trend. Missing classes reduces internal performance, so catch up with notes and speak to the teacher."),
        ("Academic risk categories", "policy", "all",
         f"Risk is based on SGPA. High risk means SGPA below {hi:g}; Moderate risk means SGPA below {mo:g}; Low risk means SGPA of {mo:g} or more. "
         "The next-semester risk shown in the app is a statistical estimate from synthetic demo data, not a guarantee and never an automatic decision about a student."),
        ("Using predictions responsibly (staff guidance)", "policy", "staff",
         "Predictions and clusters are estimates to help teachers prioritise supportive conversations. They must not be used for automatic decisions, labels, penalties or grading. "
         "Check the SHAP explanation to see which factors drove an estimate, discuss with the student, and treat feedback entries as documented observations rather than disciplinary judgements."),
        ("Teacher feedback keywords", "policy", "all",
         "Teachers record feedback with predefined keywords. Improvement-related: sleeping in class, coming late to class, always coming late, using phone in class, talking during class, eating in class, "
         "using phone during class tests, needs improvement in class participation. Positive: actively participating, consistently submitting assignments, showing improvement, good classroom participation, consistent academic effort."),
    ]


def study_docs() -> list[Doc]:
    return [(f"Study topic: {title}", "study", "all", f"{title}. {text}") for _, title, text in TOPICS]


def help_docs() -> list[Doc]:
    docs: list[Doc] = []
    for name, label in (("user_guide.md", "App guide"), ("curriculum.md", "Curriculum plan")):
        path = PROJECT_ROOT / "docs" / name
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for part in re.split(r"^## ", text, flags=re.M)[1:]:
            heading, _, body = part.partition("\n")
            body = re.sub(r"[|*`>#-]{1,}", " ", body)
            body = re.sub(r"\s+", " ", body).strip()
            if len(body) < 40:
                continue
            audience = "staff" if heading.strip().lower() in ("teachers", "administrators") else "all"
            docs.append((f"{label} - {heading.strip()}", "help", audience, body[:6000]))
    return docs


def all_builtin(conn: sqlite3.Connection) -> list[Doc]:
    return curriculum_docs(conn) + policy_docs(conn) + study_docs() + help_docs()
