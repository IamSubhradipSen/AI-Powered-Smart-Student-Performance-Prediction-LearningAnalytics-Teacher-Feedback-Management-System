"""Migration 004: replace the repeated 5-subject demo curriculum with the real 8-semester curriculum plan.

Kept untouched : students, teachers, user accounts, semesters, settings, grade scale, templates, feedback keywords.
Rebuilt        : subjects, enrolments, teaching assignments, assessment components/scores, subject and semester
                 results, attendance (+ monthly log), feedback, study plans, model registry and prediction history.

Each student keeps their academic character: the new marks and attendance are generated around that student's
ORIGINAL per-semester average marks and attendance, so strong/weak students and trends carry over. A backup of the
database is taken by the migration runner before this runs. All data is synthetic.
"""
from __future__ import annotations

import random
import sqlite3
from collections import defaultdict
from datetime import date, timedelta

from src.database import curriculum_data as D
from src.database.migrations_v2 import FIXED_INTERNAL, TEMPLATES, _split_attendance, feedback_fingerprint
from src.services import grading
from src.services import settings as cfg

TYPE_BONUS = {"Theory": 0.0, "Lab": 2.5, "Embedded": 1.0, "Project": 4.0, "Soft skill": 3.0, "Online": 2.0, "Basket": 1.0}
TEMPLATE_CYCLE = ["A", "B", "C"]
TEACHERS_BY_SECTION = {"A": ["TCH001", "TCH002", "TCH003", "TCH004", "TCH005"], "B": ["TCH006", "TCH007", "TCH008", "TCH009", "TCH010"]}
ACADEMIC_YEAR = "2024-25"
WIPE_ORDER = ["feedback_items", "teacher_feedback", "study_tasks", "study_plans", "ml_predictions", "ml_models", "agent_proposals", "agent_runs",
              "attendance_log", "attendance", "assessment_scores", "assessment_components", "subject_results", "semester_results",
              "enrollments", "teaching_assignments", "subjects"]


def _cols(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def semester_end(sem: int) -> str:
    year = 2024 + (sem - 1) // 2
    return f"{year}-06-30" if sem % 2 == 1 else f"{year}-12-30"


def m004_curriculum(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS curriculum_categories(category TEXT PRIMARY KEY, description TEXT NOT NULL, credits_required REAL NOT NULL, "
                 "max_credits REAL NOT NULL, graded INTEGER NOT NULL DEFAULT 1, display_order INTEGER NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS curriculum_courses(course_code TEXT PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL REFERENCES curriculum_categories(category), "
                 "course_type TEXT NOT NULL, ltpj TEXT, credits REAL NOT NULL, semester_id INTEGER, status TEXT NOT NULL)")
    for name, ddl in (("category", "TEXT"), ("course_type", "TEXT"), ("ltpj", "TEXT")):
        if name not in _cols(conn, "subjects"):
            conn.execute(f"ALTER TABLE subjects ADD COLUMN {name} {ddl}")
    if conn.execute("SELECT COUNT(*) FROM subjects WHERE category IS NOT NULL").fetchone()[0]:
        return  # already migrated

    # ---- baselines from the original data (so each student keeps their character) -------------------------
    base_total = {(r[0], r[1]): r[2] for r in conn.execute("SELECT student_id, semester_id, AVG(total_marks) FROM subject_results GROUP BY 1,2")}
    base_att = {(r[0], r[1]): r[2] for r in conn.execute(
        "SELECT a.student_id, s.semester_id, AVG(100.0*a.classes_attended/a.classes_held) FROM attendance a JOIN subjects s USING(subject_id) GROUP BY 1,2")}
    students = [(r[0], r[1]) for r in conn.execute("SELECT student_id, section FROM students ORDER BY student_id")]
    for t in WIPE_ORDER:
        conn.execute(f"DELETE FROM {t}")

    # ---- categories + catalogue ---------------------------------------------------------------------
    conn.execute("DELETE FROM curriculum_courses")
    conn.execute("DELETE FROM curriculum_categories")
    for cat, (desc, req, mx, graded, order) in D.CATEGORIES.items():
        conn.execute("INSERT INTO curriculum_categories VALUES (?,?,?,?,?,?)", (cat, desc, req, mx, graded, order))
    plan_sem = {code: sem for sem, codes in D.PLAN.items() for code in codes}
    for code, title, cat, ctype, ltpj, credits in D.CATALOGUE:
        status = "planned" if code in plan_sem else ("non_graded" if cat in ("NGCR", "BC") else "elective_pool")
        conn.execute("INSERT INTO curriculum_courses VALUES (?,?,?,?,?,?,?,?)", (code, title, cat, ctype, ltpj, credits, plan_sem.get(code), status))

    # ---- subjects, components, assignments --------------------------------------------------------------
    cat_of = {c[0]: c for c in D.CATALOGUE}
    ordered = [(sem, code) for sem in sorted(D.PLAN) for code in D.PLAN[sem]]
    subjects: dict[int, list[dict]] = defaultdict(list)
    for idx, (sem, code) in enumerate(ordered):
        _, title, cat, ctype, ltpj, credits = cat_of[code]
        sid = f"{code}_S{sem}"
        tmpl = TEMPLATE_CYCLE[idx % 3]
        conn.execute("INSERT INTO subjects(subject_id, subject_code, subject_name, semester_id, credits, template_id, category, course_type, ltpj) VALUES (?,?,?,?,?,?,?,?,?)",
                     (sid, code, title, sem, credits, tmpl, cat, ctype, ltpj))
        comps = [(n, t, m) for n, t, m in FIXED_INTERNAL] + [(n, t, 10.0) for n, t in TEMPLATES[tmpl][2]]
        comp_ids = []
        for order, (n, t, m) in enumerate(comps, start=1):
            cur = conn.execute("INSERT INTO assessment_components(subject_id, component_name, component_type, max_marks, display_order) VALUES (?,?,?,?,?)", (sid, n, t, m, order))
            comp_ids.append((int(cur.lastrowid), m))
        subjects[sem].append({"id": sid, "code": code, "credits": credits, "ctype": ctype, "comps": comp_ids, "idx": idx})
        team_slot = (idx * 5) // len(ordered)           # 5 contiguous groups of subjects -> 5 teachers per section
        for section, team in TEACHERS_BY_SECTION.items():
            conn.execute("INSERT INTO teaching_assignments(teacher_id, subject_id, section, academic_year) VALUES (?,?,?,?)", (team[team_slot], sid, section, ACADEMIC_YEAR))
    teacher_of = {(r[0], r[1]): r[2] for r in conn.execute("SELECT subject_id, section, teacher_id FROM teaching_assignments")}

    # ---- enrolments + results ---------------------------------------------------------------------------
    rng = random.Random(2027)
    effect = {code: rng.gauss(0, 2.2) + TYPE_BONUS.get(cat_of[code][3], 0.0) for _, code in ordered}
    scale = cfg.load_grade_scale(conn)
    results, scores, att_rows, att_logs = [], [], [], []
    for sid, _section in students:
        for sem, subs in subjects.items():
            bt = base_total.get((sid, sem), 66.0)
            ba = base_att.get((sid, sem), 82.0)
            for s in subs:
                conn.execute("INSERT INTO enrollments(student_id, subject_id) VALUES (?,?)", (sid, s["id"]))
                att_pct = min(100.0, max(40.0, ba + rng.gauss(0, 5.5) + (2.0 if s["ctype"] in ("Lab", "Project") else 0.0)))
                target = bt + effect[s["code"]] + rng.gauss(0, 5.0) - max(0.0, 70.0 - att_pct) * 0.2
                target = min(99.5, max(12.0, target))
                p_int = min(0.97, max(0.15, target / 100 + rng.gauss(0, 0.05)))
                internal = 0.0
                for comp_id, mx in s["comps"]:
                    val = round(min(1.0, max(0.0, p_int + rng.gauss(0, 0.07))) * mx * 2) / 2
                    internal += val
                    scores.append((sid, comp_id, val))
                final = round(min(100.0, max(0.0, (target - internal) / 0.4 + rng.gauss(0, 1.5))), 1)
                total = grading.total_marks(internal, final)
                rule = cfg.grade_for(total, scale)
                results.append((sid, s["id"], sem, internal, final, total, rule.grade, rule.grade_point))
                held = max(8, round(min(s["credits"], 3.0) * 13) + rng.randint(-2, 2))
                attended = min(held, max(0, round(held * att_pct / 100)))
                att_rows.append((sid, s["id"], held, attended, semester_end(sem)))
                for m, (h, a) in enumerate(_split_attendance(rng, held, attended), start=1):
                    att_logs.append((sid, s["id"], m, h, a))
    conn.executemany("INSERT INTO subject_results(student_id, subject_id, semester_id, internal_total, final_exam_marks, total_marks, grade, grade_point) VALUES (?,?,?,?,?,?,?,?)", results)
    conn.executemany("INSERT INTO assessment_scores(student_id, component_id, marks_obtained, recorded_at) VALUES (?,?,?, CURRENT_TIMESTAMP)", scores)
    conn.executemany("INSERT INTO attendance(student_id, subject_id, classes_held, classes_attended, attendance_date) VALUES (?,?,?,?,?)", att_rows)
    conn.executemany("INSERT INTO attendance_log(student_id, subject_id, month_index, classes_held, classes_attended) VALUES (?,?,?,?,?)", att_logs)
    for sid, _ in students:
        grading.recalc_student(conn, sid)
    _generate_feedback(conn, rng, students, subjects, teacher_of)


def _generate_feedback(conn: sqlite3.Connection, rng: random.Random, students: list[tuple[str, str]], subjects: dict[int, list[dict]],
                       teacher_of: dict[tuple[str, str], str]) -> None:
    kw = {r[1]: r[0] for r in conn.execute("SELECT keyword_id, keyword FROM feedback_keywords")}
    pos = [kw[n] for n in ("Actively participating", "Consistently submitting assignments", "Showing improvement", "Good classroom participation", "Consistent academic effort")]
    neg = [kw[n] for n in ("Sleeping in class", "Coming late to class", "Always coming late", "Using phone in class", "Talking during class", "Eating in class",
                           "Using phone during class tests", "Needs improvement in class participation")]
    cgpa = {r[0]: r[1] for r in conn.execute("SELECT student_id, AVG(sgpa) FROM semester_results GROUP BY student_id")}
    ranked = sorted(cgpa, key=cgpa.get)
    low, high = set(ranked[:25]), set(ranked[-30:])
    section = dict(students)
    cap = date(2026, 12, 15)
    comments_pos = ["Positive classroom observation recorded.", "Keep up the good work.", "Noted improvement this month.", ""]
    comments_neg = ["Please discuss this observation with the student.", "Observed in several sessions.", "", "Follow-up suggested."]
    made = 0

    def add(student_id: str, positive: bool) -> None:
        nonlocal made
        sem = rng.randint(1, 8)
        sub = rng.choice(subjects[sem])
        teacher_id = teacher_of[(sub["id"], section[student_id])]
        ids = sorted(rng.sample(pos if positive else neg, rng.randint(1, 2)))
        comment = rng.choice(comments_pos if positive else comments_neg)
        end = date.fromisoformat(semester_end(sem)) - timedelta(days=10)
        start = end - timedelta(days=140)
        if start > cap:
            start = cap - timedelta(days=120); end = cap
        day = min(end, cap)
        day = start + timedelta(days=rng.randint(0, max(0, (day - start).days)))
        created = f"{day.isoformat()}T{rng.randint(8, 16):02d}:{rng.randint(0, 59):02d}:00"
        fp = feedback_fingerprint(student_id, teacher_id, sub["id"], ids, comment, day.isoformat())
        if conn.execute("SELECT 1 FROM teacher_feedback WHERE fingerprint=?", (fp,)).fetchone():
            return
        cur = conn.execute("INSERT INTO teacher_feedback(student_id, teacher_id, subject_id, semester_id, comment, created_at, status, fingerprint) VALUES (?,?,?,?,?,?, 'visible', ?)",
                           (student_id, teacher_id, sub["id"], sem, comment, created, fp))
        conn.executemany("INSERT INTO feedback_items(feedback_id, keyword_id) VALUES (?,?)", [(cur.lastrowid, i) for i in ids])
        made += 1

    for sid, _ in students:
        if sid in low:
            for _ in range(rng.randint(2, 4)):
                add(sid, False)
            if rng.random() < 0.5:
                add(sid, True)
        elif sid in high:
            for _ in range(rng.randint(1, 3)):
                add(sid, True)
        elif rng.random() < 0.45:
            add(sid, rng.random() < 0.55)
