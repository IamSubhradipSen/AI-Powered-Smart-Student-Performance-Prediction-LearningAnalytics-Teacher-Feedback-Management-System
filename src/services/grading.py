"""Marks, grade, SGPA and CGPA calculations (pure functions + DB recalculation)."""
from __future__ import annotations

import sqlite3

from src.services import settings as cfg


def scaled_final(final_raw: float, scaled_to: float = 40.0, final_max: float = 100.0) -> float:
    return final_raw * scaled_to / final_max


def total_marks(internal_total: float, final_raw: float, scaled_to: float = 40.0, final_max: float = 100.0) -> float:
    """Subject total = internal (60) + final exam scaled to 40."""
    return round(internal_total + scaled_final(final_raw, scaled_to, final_max), 1)


def credit_weighted_mean(pairs: list[tuple[float, float]]) -> float:
    """pairs of (grade_point, credits) -> weighted mean, 0 if there are no credits."""
    credits = sum(c for _, c in pairs)
    return round(sum(g * c for g, c in pairs) / credits, 2) if credits else 0.0


def sgpa(subject_results: list[tuple[float, float]]) -> float:
    return credit_weighted_mean(subject_results)


def cgpa_progression(semester_pairs: list[list[tuple[float, float]]]) -> list[float]:
    """Cumulative CGPA after each semester. Input: per-semester list of (grade_point, credits)."""
    out, acc = [], []
    for sem in semester_pairs:
        acc.extend(sem)
        out.append(credit_weighted_mean(acc))
    return out


def recalc_student(conn: sqlite3.Connection, student_id: str) -> None:
    """Rebuild SGPA, CGPA and credits_earned for every semester of one student from subject_results."""
    fail_earns = cfg.get_setting(conn, "fail_earns_credits", "0") == "1"
    rows = conn.execute(
        "SELECT r.semester_id, r.grade_point, s.credits, r.grade FROM subject_results r "
        "JOIN subjects s ON s.subject_id = r.subject_id WHERE r.student_id = ? ORDER BY r.semester_id",
        (student_id,),
    ).fetchall()
    scale = {g.grade: g for g in cfg.load_grade_scale(conn)}
    by_sem: dict[int, list[tuple[float, float]]] = {}
    earned: dict[int, int] = {}
    for sem, gp, credits, grade in rows:
        by_sem.setdefault(sem, []).append((gp, credits))
        passed = scale[grade].is_pass if grade in scale else gp > 0
        earned[sem] = earned.get(sem, 0) + (credits if (passed or fail_earns) else 0)
    sems = sorted(by_sem)
    cgpas = cgpa_progression([by_sem[s] for s in sems])
    for sem, cg in zip(sems, cgpas):
        conn.execute(
            "INSERT INTO semester_results(student_id, semester_id, sgpa, cgpa, credits_earned) VALUES (?,?,?,?,?) "
            "ON CONFLICT(student_id, semester_id) DO UPDATE SET sgpa=excluded.sgpa, cgpa=excluded.cgpa, "
            "credits_earned=excluded.credits_earned",
            (student_id, sem, sgpa(by_sem[sem]), cg, earned.get(sem, 0)),
        )
