"""Rule-based weak-subject detection and weekly study plans (transparent, no black box)."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pandas as pd

from src.authentication import access
from src.authentication.service import AuthUser
from src.database.audit import record_audit, utc_now_iso
from src.services import academics
from src.services import settings as cfg

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def weak_subjects(conn: sqlite3.Connection, user: AuthUser, student_id: str, semester_id: int | None = None) -> pd.DataFrame:
    """Rank the semester's subjects by a weakness score built from recorded marks, internal % and attendance.

    weakness = 0.60*(100 - total marks) + 0.25*(100 - attendance %) + 0.15*(100 - internal %)
    """
    res = academics.subject_results(conn, user, student_id)
    if res.empty:
        return pd.DataFrame()
    sem = semester_id or int(res["semester_id"].max())
    res = res[res["semester_id"] == sem].copy()
    att = academics.attendance(conn, user, student_id, sem)[["subject_id", "attendance_pct"]]
    df = res.merge(att, on="subject_id", how="left")
    df["internal_pct"] = (df["internal_total"] / 60 * 100).round(1)
    df["weakness"] = (0.60 * (100 - df["total_marks"]) + 0.25 * (100 - df["attendance_pct"].fillna(100)) + 0.15 * (100 - df["internal_pct"])).round(1)
    weak_below = cfg.get_float(conn, "weak_subject_marks_below", 60.0)
    warn = cfg.attendance_thresholds(conn)[0]

    def reasons(r: pd.Series) -> str:
        out = []
        if r["total_marks"] < weak_below:
            out.append(f"total {r['total_marks']:.0f} is below {weak_below:.0f}")
        if r["internal_pct"] < weak_below:
            out.append(f"internal marks {r['internal_pct']:.0f}%")
        if pd.notna(r["attendance_pct"]) and r["attendance_pct"] < warn:
            out.append(f"attendance {r['attendance_pct']:.0f}%")
        return "; ".join(out) or "on track"

    df["reason"] = df.apply(reasons, axis=1)
    df["is_weak"] = df["total_marks"] < weak_below
    return df.sort_values("weakness", ascending=False).reset_index(drop=True)[
        ["subject_id", "subject_code", "subject_name", "total_marks", "grade", "internal_pct", "attendance_pct", "weakness", "is_weak", "reason"]]


def build_plan(weak_df: pd.DataFrame, weekly_hours: float = 14.0) -> list[dict]:
    """Distribute weekly hours over subjects in proportion to weakness (min 1h each), 1-1.5h blocks across 7 days."""
    if weak_df.empty:
        return []
    weights = weak_df["weakness"].clip(lower=5.0)
    raw = weights / weights.sum() * weekly_hours
    hours = raw.clip(lower=1.0)
    hours = (hours / hours.sum() * weekly_hours).round(1)
    blocks: list[tuple[str, str, float, str]] = []
    for (_, r), h in zip(weak_df.iterrows(), hours):
        remaining = float(h)
        part = 1
        while remaining > 0.01:
            b = min(1.5, remaining) if remaining >= 1.0 else remaining
            blocks.append((r["subject_id"], r["subject_name"], round(b, 1), _task_text(r, part)))
            remaining = round(remaining - b, 1)
            part += 1
    day_load = [0.0] * 7
    tasks: list[dict] = []
    last_day_for_subject: dict[str, int] = {}
    for sid, name, h, text in blocks:  # blocks are already ordered by weakness
        order = sorted(range(7), key=lambda d: (day_load[d] + (3.0 if last_day_for_subject.get(sid) == d else 0.0), d))
        d = order[0]
        day_load[d] += h
        last_day_for_subject[sid] = d
        tasks.append({"subject_id": sid, "subject_name": name, "day_of_week": d, "task": text, "hours": h})
    return sorted(tasks, key=lambda t: (t["day_of_week"], -t["hours"]))


def _task_text(r: pd.Series, part: int) -> str:
    name = r["subject_name"]
    if part == 1 and r["internal_pct"] < 60:
        return f"{name}: revise internal-test topics and redo missed questions"
    if part == 1 and pd.notna(r["attendance_pct"]) and r["attendance_pct"] < 75:
        return f"{name}: catch up on missed lectures (copy notes, watch recordings)"
    if r["is_weak"]:
        return f"{name}: practise problems on weak topics, then ask your teacher about anything unclear"
    return f"{name}: short revision of notes and one past-paper question set"


def save_plan(conn: sqlite3.Connection, user: AuthUser, student_id: str, tasks: list[dict], summary: str = "") -> int:
    access.require_student_access(conn, user, student_id)
    if user.role not in ("student", "admin"):
        raise PermissionError("Only the student can save their own study plan.")
    monday = date.today() - timedelta(days=date.today().weekday())
    cur = conn.execute("INSERT INTO study_plans(student_id, week_start, created_at, summary) VALUES (?,?,?,?)",
                       (student_id, monday.isoformat(), utc_now_iso(), summary))
    conn.executemany("INSERT INTO study_tasks(plan_id, student_id, subject_id, day_of_week, task, hours) VALUES (?,?,?,?,?,?)",
                     [(cur.lastrowid, student_id, t["subject_id"], t["day_of_week"], t["task"], t["hours"]) for t in tasks])
    record_audit(conn, user.user_id, "study_plan_saved", "study_plans", str(cur.lastrowid))
    conn.commit()
    return int(cur.lastrowid)


def latest_plan(conn: sqlite3.Connection, user: AuthUser, student_id: str) -> tuple[dict | None, pd.DataFrame]:
    access.require_student_access(conn, user, student_id)
    plan = conn.execute("SELECT plan_id, week_start, created_at, summary FROM study_plans WHERE student_id=? ORDER BY plan_id DESC LIMIT 1",
                        (student_id,)).fetchone()
    if plan is None:
        return None, pd.DataFrame()
    tasks = pd.read_sql_query("SELECT t.task_id, t.day_of_week, t.task, t.hours, t.is_done, s.subject_name FROM study_tasks t "
                              "LEFT JOIN subjects s USING(subject_id) WHERE t.plan_id=? ORDER BY t.day_of_week, t.task_id", conn, params=[plan["plan_id"]])
    tasks["day"] = tasks["day_of_week"].map(lambda d: DAYS[int(d)])
    return dict(plan), tasks


def set_task_done(conn: sqlite3.Connection, user: AuthUser, task_id: int, done: bool) -> None:
    row = conn.execute("SELECT student_id FROM study_tasks WHERE task_id=?", (task_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown task")
    if user.role != "student" or user.student_id != row[0]:
        raise PermissionError("You can only update your own study goals.")
    conn.execute("UPDATE study_tasks SET is_done=?, completed_at=? WHERE task_id=?", (int(done), utc_now_iso() if done else None, task_id))
    conn.commit()
