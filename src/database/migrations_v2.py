"""Migrations 002 (schema for the full application) and 003 (demo-data fixes).

Both are additive/idempotent. 003 only repairs derived or missing demo data:
* ``credits_earned`` now excludes failed (F) subjects,
* the feedback keyword list matches the project specification,
* positive/improvement feedback rows are added so every keyword is represented,
* a monthly attendance breakdown is generated (it sums exactly to the existing
  per-subject attendance totals, which are NOT changed).
"""
from __future__ import annotations

import hashlib
import random
import sqlite3

SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS app_settings(
        key TEXT PRIMARY KEY, value TEXT NOT NULL, description TEXT, updated_at TEXT)""",
    """CREATE TABLE IF NOT EXISTS grade_scale(
        grade TEXT PRIMARY KEY, min_marks REAL NOT NULL, grade_point REAL NOT NULL,
        is_pass INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS assessment_templates(
        template_id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT)""",
    """CREATE TABLE IF NOT EXISTS assessment_template_components(
        template_id TEXT NOT NULL REFERENCES assessment_templates(template_id) ON DELETE CASCADE,
        component_name TEXT NOT NULL, component_type TEXT NOT NULL,
        max_marks REAL NOT NULL, display_order INTEGER NOT NULL,
        PRIMARY KEY(template_id, component_name))""",
    """CREATE TABLE IF NOT EXISTS attendance_log(
        id INTEGER PRIMARY KEY, student_id TEXT NOT NULL REFERENCES students(student_id),
        subject_id TEXT NOT NULL REFERENCES subjects(subject_id), month_index INTEGER NOT NULL,
        classes_held INTEGER NOT NULL, classes_attended INTEGER NOT NULL,
        UNIQUE(student_id, subject_id, month_index))""",
    """CREATE TABLE IF NOT EXISTS study_plans(
        plan_id INTEGER PRIMARY KEY, student_id TEXT NOT NULL REFERENCES students(student_id),
        week_start TEXT NOT NULL, created_at TEXT NOT NULL, summary TEXT)""",
    """CREATE TABLE IF NOT EXISTS study_tasks(
        task_id INTEGER PRIMARY KEY, plan_id INTEGER NOT NULL REFERENCES study_plans(plan_id) ON DELETE CASCADE,
        student_id TEXT NOT NULL, subject_id TEXT, day_of_week INTEGER NOT NULL, task TEXT NOT NULL,
        hours REAL NOT NULL, is_done INTEGER NOT NULL DEFAULT 0, completed_at TEXT)""",
    """CREATE TABLE IF NOT EXISTS ml_models(
        model_id INTEGER PRIMARY KEY, task TEXT NOT NULL, version TEXT NOT NULL, algorithm TEXT NOT NULL,
        metrics_json TEXT, params_json TEXT, path TEXT NOT NULL, n_train INTEGER, created_at TEXT NOT NULL,
        created_by TEXT, is_active INTEGER NOT NULL DEFAULT 0, notes TEXT, UNIQUE(task, version))""",
    """CREATE TABLE IF NOT EXISTS ml_predictions(
        prediction_id INTEGER PRIMARY KEY, student_id TEXT NOT NULL, subject_id TEXT, semester_id INTEGER,
        task TEXT NOT NULL, prediction REAL, label TEXT, probabilities_json TEXT, model_version TEXT,
        created_at TEXT NOT NULL, created_by TEXT)""",
    """CREATE TABLE IF NOT EXISTS agent_runs(
        run_id INTEGER PRIMARY KEY, agent TEXT NOT NULL, actor_user_id TEXT NOT NULL, target TEXT,
        input_json TEXT, output_json TEXT, tools_json TEXT, status TEXT NOT NULL, created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS agent_proposals(
        proposal_id INTEGER PRIMARY KEY, run_id INTEGER REFERENCES agent_runs(run_id), student_id TEXT,
        proposal_type TEXT NOT NULL, description TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
        created_by TEXT NOT NULL, created_at TEXT NOT NULL, decided_by TEXT, decided_at TEXT, decision_note TEXT)""",
    "CREATE INDEX IF NOT EXISTS idx_attendance_log_student ON attendance_log(student_id, subject_id)",
    "CREATE INDEX IF NOT EXISTS idx_study_tasks_plan ON study_tasks(plan_id)",
    "CREATE INDEX IF NOT EXISTS idx_pred_student ON ml_predictions(student_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_enroll_subject ON enrollments(subject_id)",
    "CREATE INDEX IF NOT EXISTS idx_scores_component ON assessment_scores(component_id)",
]

DEFAULT_SETTINGS = {
    "risk_high_sgpa_below": ("6.0", "SGPA below this value = High risk"),
    "risk_moderate_sgpa_below": ("7.0", "SGPA below this value (and not High) = Moderate risk"),
    "attendance_warning_pct": ("75", "Attendance below this % shows a warning"),
    "attendance_critical_pct": ("65", "Attendance below this % is critical"),
    "weak_subject_marks_below": ("60", "Subject total below this is treated as a weak subject"),
    "fail_earns_credits": ("0", "1 = credits are earned even for failed (F) subjects"),
    "internal_max": ("60", "Internal assessment total"),
    "final_exam_max": ("100", "Raw final exam marks"),
    "final_exam_scaled_to": ("40", "Final exam is scaled to this value"),
}

# Illustrative thresholds that reproduce the Phase 1 data. Editable by the admin.
DEFAULT_GRADES = [("S", 90, 10, 1), ("A", 80, 9, 1), ("B", 70, 8, 1), ("C", 60, 7, 1), ("D", 50, 6, 1), ("E", 40, 5, 1), ("F", 0, 0, 0)]

TEMPLATES = {
    "A": ("Template A", "Quiz 1, Quiz 2, Digital Assignment", [("Quiz 1", "quiz"), ("Quiz 2", "quiz"), ("DA 1", "assignment")]),
    "B": ("Template B", "Quiz 1, Quiz 2, Quiz 3", [("Quiz 1", "quiz"), ("Quiz 2", "quiz"), ("Quiz 3", "quiz")]),
    "C": ("Template C", "Digital Assignment 1, Digital Assignment 2, Quiz", [("DA 1", "assignment"), ("DA 2", "assignment"), ("Quiz 1", "quiz")]),
}
FIXED_INTERNAL = [("Internal 1", "internal_test", 15.0), ("Internal 2", "internal_test", 15.0)]

KEYWORDS = [  # (name, category) category: observation = negative/improvement, positive
    ("Sleeping in class", "observation"), ("Coming late to class", "observation"), ("Always coming late", "observation"),
    ("Using phone in class", "observation"), ("Talking during class", "observation"), ("Eating in class", "observation"),
    ("Using phone during class tests", "observation"), ("Needs improvement in class participation", "observation"),
    ("Actively participating", "positive"), ("Consistently submitting assignments", "positive"),
    ("Showing improvement", "positive"), ("Good classroom participation", "positive"), ("Consistent academic effort", "positive"),
]
RENAMES = {"Using phone during class test": "Using phone during class tests", "Actively participating in class": "Actively participating"}


def feedback_fingerprint(student_id: str, teacher_id: str, subject_id: str, keyword_ids: list[int], comment: str, day: str) -> str:
    raw = "|".join([student_id, teacher_id, subject_id, ",".join(str(k) for k in sorted(keyword_ids)), (comment or "").strip().lower(), day])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cols(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def _add_col(conn: sqlite3.Connection, table: str, name: str, ddl: str) -> None:
    if name not in _cols(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def m002_features_schema(conn: sqlite3.Connection) -> None:
    for stmt in SCHEMA_STATEMENTS:
        conn.execute(stmt)
    _add_col(conn, "students", "department", "TEXT")
    _add_col(conn, "students", "current_semester", "INTEGER")
    _add_col(conn, "subjects", "template_id", "TEXT")
    _add_col(conn, "teacher_feedback", "fingerprint", "TEXT")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_feedback_fingerprint ON teacher_feedback(fingerprint)")
    for key, (val, desc) in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO app_settings(key, value, description) VALUES (?,?,?)", (key, val, desc))
    if conn.execute("SELECT COUNT(*) FROM grade_scale").fetchone()[0] == 0:
        conn.executemany("INSERT INTO grade_scale(grade, min_marks, grade_point, is_pass) VALUES (?,?,?,?)", DEFAULT_GRADES)
    for tid, (name, desc, comps) in TEMPLATES.items():
        conn.execute("INSERT OR IGNORE INTO assessment_templates(template_id, name, description) VALUES (?,?,?)", (tid, name, desc))
        order = 3
        for cname, ctype in comps:
            conn.execute(
                "INSERT OR IGNORE INTO assessment_template_components VALUES (?,?,?,?,?)", (tid, cname, ctype, 10.0, order))
            order += 1


def _detect_template(names: set[str]) -> str | None:
    for tid, (_, _, comps) in TEMPLATES.items():
        if {c for c, _ in comps} | {"Internal 1", "Internal 2"} == names:
            return tid
    return None


def _split_attendance(rng: random.Random, held: int, attended: int, months: int = 4) -> list[tuple[int, int]]:
    base = held // months
    helds = [base] * months
    for i in range(held - base * months):
        helds[i] += 1
    weights = [max(0.05, 1 + rng.uniform(-0.12, 0.12)) for _ in range(months)]
    raw = [h * w for h, w in zip(helds, weights)]
    scale = attended / sum(raw) if sum(raw) else 0
    atts = [min(h, max(0, round(r * scale))) for h, r in zip(helds, raw)]
    diff = attended - sum(atts)
    guard = 0
    while diff != 0 and guard < 500:
        i = rng.randrange(months)
        if diff > 0 and atts[i] < helds[i]:
            atts[i] += 1; diff -= 1
        elif diff < 0 and atts[i] > 0:
            atts[i] -= 1; diff += 1
        guard += 1
    return list(zip(helds, atts))


def m003_demo_data(conn: sqlite3.Connection) -> None:
    rng = random.Random(2026)
    # --- students: department / current semester -----------------------------------------
    conn.execute("UPDATE students SET department = COALESCE(department, 'SCOPE'), "
                 "current_semester = COALESCE(current_semester, (SELECT MAX(semester_id) FROM semesters))")
    # --- subject assessment templates --------------------------------------------------
    for (sid,) in conn.execute("SELECT subject_id FROM subjects WHERE template_id IS NULL").fetchall():
        names = {r[0] for r in conn.execute("SELECT component_name FROM assessment_components WHERE subject_id=?", (sid,))}
        conn.execute("UPDATE subjects SET template_id=? WHERE subject_id=?", (_detect_template(names), sid))
    # --- credits earned excludes failed subjects ---------------------------------------
    conn.execute(
        "UPDATE semester_results SET credits_earned = COALESCE((SELECT SUM(s.credits) FROM subject_results r "
        "JOIN subjects s ON s.subject_id=r.subject_id WHERE r.student_id=semester_results.student_id "
        "AND r.semester_id=semester_results.semester_id AND r.grade <> 'F'), 0)")
    # --- feedback keywords ------------------------------------------------------------------
    for old, new in RENAMES.items():
        conn.execute("UPDATE feedback_keywords SET keyword=? WHERE keyword=?", (new, old))
    for name, cat in KEYWORDS:
        row = conn.execute("SELECT keyword_id FROM feedback_keywords WHERE keyword=?", (name,)).fetchone()
        if row:
            conn.execute("UPDATE feedback_keywords SET category=?, is_active=1 WHERE keyword_id=?", (cat, row[0]))
        else:
            conn.execute("INSERT INTO feedback_keywords(keyword, category, is_active) VALUES (?,?,1)", (name, cat))
    kw = {r["keyword"] if isinstance(r, sqlite3.Row) else r[1]: (r[0]) for r in conn.execute("SELECT keyword_id, keyword FROM feedback_keywords")}
    # --- fingerprints for existing feedback ----------------------------------------------
    for fid, st, tc, sj, cm, created in conn.execute(
            "SELECT feedback_id, student_id, teacher_id, subject_id, comment, created_at FROM teacher_feedback "
            "WHERE fingerprint IS NULL").fetchall():
        ids = [r[0] for r in conn.execute("SELECT keyword_id FROM feedback_items WHERE feedback_id=?", (fid,))]
        conn.execute("UPDATE teacher_feedback SET fingerprint=? WHERE feedback_id=?",
                     (feedback_fingerprint(st, tc, sj, ids, cm or "", (created or "")[:10]), fid))
    # --- extra feedback so positive keywords exist in the demo ---------------------------
    positive_present = conn.execute(
        "SELECT COUNT(*) FROM feedback_items fi JOIN feedback_keywords k USING(keyword_id) WHERE k.category='positive'").fetchone()[0]
    if positive_present == 0:
        _seed_feedback(conn, rng, kw)
    # --- monthly attendance breakdown ---------------------------------------------------
    if conn.execute("SELECT COUNT(*) FROM attendance_log").fetchone()[0] == 0:
        rows = conn.execute("SELECT student_id, subject_id, classes_held, classes_attended FROM attendance").fetchall()
        batch = []
        for st, sj, held, att in rows:
            for m, (h, a) in enumerate(_split_attendance(rng, held, att), start=1):
                batch.append((st, sj, m, h, a))
        conn.executemany("INSERT INTO attendance_log(student_id, subject_id, month_index, classes_held, classes_attended) "
                         "VALUES (?,?,?,?,?)", batch)


def _seed_feedback(conn: sqlite3.Connection, rng: random.Random, kw: dict[str, int]) -> None:
    pos = [kw[n] for n, c in KEYWORDS if c == "positive"]
    neg_improve = [kw[n] for n, c in KEYWORDS if c == "observation" and n not in ("Using phone during class tests",)]
    top = [r[0] for r in conn.execute(
        "SELECT student_id FROM semester_results GROUP BY student_id ORDER BY AVG(sgpa) DESC LIMIT 30")]
    low = [r[0] for r in conn.execute(
        "SELECT student_id FROM semester_results GROUP BY student_id ORDER BY AVG(sgpa) ASC LIMIT 20")]
    comments_pos = ["Positive classroom observation recorded.", "Keep up the good work.", "Noted improvement this month.", ""]
    comments_neg = ["Please discuss this observation with the student.", "Observed in several sessions.", "", "Follow-up suggested."]

    def add(student_id: str, positive: bool) -> None:
        sec = conn.execute("SELECT section FROM students WHERE student_id=?", (student_id,)).fetchone()[0]
        sem = rng.randint(1, 8)
        ta = conn.execute(
            "SELECT ta.teacher_id, ta.subject_id FROM teaching_assignments ta JOIN subjects s USING(subject_id) "
            "WHERE ta.section=? AND s.semester_id=?", (sec, sem)).fetchall()
        if not ta:
            return
        teacher_id, subject_id = rng.choice(ta)
        k = rng.randint(1, 2)
        ids = sorted(rng.sample(pos if positive else neg_improve, k))
        comment = rng.choice(comments_pos if positive else comments_neg)
        day = f"2026-{rng.randint(1, 11):02d}-{rng.randint(1, 28):02d}"
        created = f"{day}T{rng.randint(8, 16):02d}:{rng.randint(0, 59):02d}:00"
        fp = feedback_fingerprint(student_id, teacher_id, subject_id, ids, comment, day)
        if conn.execute("SELECT 1 FROM teacher_feedback WHERE fingerprint=?", (fp,)).fetchone():
            return
        cur = conn.execute(
            "INSERT INTO teacher_feedback(student_id, teacher_id, subject_id, semester_id, comment, created_at, status, fingerprint)"
            " VALUES (?,?,?,?,?,?, 'visible', ?)", (student_id, teacher_id, subject_id, sem, comment, created, fp))
        conn.executemany("INSERT INTO feedback_items(feedback_id, keyword_id) VALUES (?,?)", [(cur.lastrowid, i) for i in ids])

    for st in top:
        for _ in range(rng.randint(1, 2)):
            add(st, True)
    for st in low:
        add(st, False)
        if rng.random() < 0.5:
            add(st, True)
