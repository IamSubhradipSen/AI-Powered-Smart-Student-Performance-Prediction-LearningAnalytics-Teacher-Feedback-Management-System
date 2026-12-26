
ROLE_PERMISSIONS = {
    "student": [
        "view_own_dashboard",
        "view_own_marks",
        "view_own_attendance",
        "view_all_own_feedback",
        "use_ai_assistant",
        "use_study_planner"
    ],

    "teacher": [
        "view_assigned_students",
        "view_student_performance",
        "submit_subject_feedback",
        "view_class_analytics",
        "generate_student_reports"
    ],

    "admin": [
        "manage_users",
        "manage_subjects",
        "manage_semesters",
        "manage_assessments",
        "manage_datasets",
        "view_system_analytics"
    ]
}


def has_permission(role, permission):
    return permission in ROLE_PERMISSIONS.get(role, [])


def require_permission(role, permission):
    if not has_permission(role, permission):
        raise PermissionError(
            f"{role} does not have permission: {permission}"
        )


def can(role: str, permission: str) -> bool:
    """Coarse capability check (the data-level checks live in src/authentication/access.py)."""
    return permission in ROLE_PERMISSIONS.get(role, [])
