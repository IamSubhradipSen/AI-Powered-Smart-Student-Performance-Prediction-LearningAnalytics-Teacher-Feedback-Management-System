# Database schema (SQLite)

Generated from the live demo database. Primary keys are marked `PK`; `->` marks foreign keys. All SQL in the application uses `?` placeholders.


## agent_proposals
Agent suggestions awaiting human approval

| Column | Type | Notes |
|---|---|---|
| proposal_id | INTEGER | PK |
| run_id | INTEGER | -> agent_runs.run_id |
| student_id | TEXT |  |
| proposal_type | TEXT | NOT NULL |
| description | TEXT | NOT NULL |
| status | TEXT | NOT NULL, default 'pending' |
| created_by | TEXT | NOT NULL |
| created_at | TEXT | NOT NULL |
| decided_by | TEXT |  |
| decided_at | TEXT |  |
| decision_note | TEXT |  |

## agent_runs
Agent run audit trail (tools used)

| Column | Type | Notes |
|---|---|---|
| run_id | INTEGER | PK |
| agent | TEXT | NOT NULL |
| actor_user_id | TEXT | NOT NULL |
| target | TEXT |  |
| input_json | TEXT |  |
| output_json | TEXT |  |
| tools_json | TEXT |  |
| status | TEXT | NOT NULL |
| created_at | TEXT | NOT NULL |

## app_settings
Configurable thresholds and rules

| Column | Type | Notes |
|---|---|---|
| key | TEXT | PK |
| value | TEXT | NOT NULL |
| description | TEXT |  |
| updated_at | TEXT |  |

## assessment_components
Per-subject components totalling 60 marks

| Column | Type | Notes |
|---|---|---|
| component_id | INTEGER | PK |
| subject_id | TEXT | -> subjects.None |
| component_name | TEXT |  |
| component_type | TEXT |  |
| max_marks | REAL |  |
| display_order | INTEGER |  |

## assessment_scores
Marks per student per component

| Column | Type | Notes |
|---|---|---|
| score_id | INTEGER | PK |
| student_id | TEXT | -> students.None |
| component_id | INTEGER | -> assessment_components.None |
| marks_obtained | REAL |  |
| recorded_at | TEXT | default CURRENT_TIMESTAMP |

## assessment_template_components
Template component marks

| Column | Type | Notes |
|---|---|---|
| template_id | TEXT | PK, NOT NULL, -> assessment_templates.template_id |
| component_name | TEXT | PK, NOT NULL |
| component_type | TEXT | NOT NULL |
| max_marks | REAL | NOT NULL |
| display_order | INTEGER | NOT NULL |

## assessment_templates
Templates A/B/C

| Column | Type | Notes |
|---|---|---|
| template_id | TEXT | PK |
| name | TEXT | NOT NULL |
| description | TEXT |  |

## attendance
Attendance totals per student and subject

| Column | Type | Notes |
|---|---|---|
| attendance_id | INTEGER | PK |
| student_id | TEXT | -> students.None |
| subject_id | TEXT | -> subjects.None |
| classes_held | INTEGER |  |
| classes_attended | INTEGER |  |
| attendance_date | TEXT |  |

## attendance_log
Monthly attendance breakdown (sums to the totals)

| Column | Type | Notes |
|---|---|---|
| id | INTEGER | PK |
| student_id | TEXT | NOT NULL, -> students.student_id |
| subject_id | TEXT | NOT NULL, -> subjects.subject_id |
| month_index | INTEGER | NOT NULL |
| classes_held | INTEGER | NOT NULL |
| classes_attended | INTEGER | NOT NULL |

## audit_log
Security and administration audit trail

| Column | Type | Notes |
|---|---|---|
| audit_id | INTEGER | PK |
| actor_user_id | TEXT | -> users.None |
| action | TEXT |  |
| entity_type | TEXT |  |
| entity_id | TEXT |  |
| details | TEXT |  |
| created_at | TEXT | default CURRENT_TIMESTAMP |

## enrollments
Which students take which subjects

| Column | Type | Notes |
|---|---|---|
| enrollment_id | INTEGER | PK |
| student_id | TEXT | -> students.None |
| subject_id | TEXT | -> subjects.None |

## feedback_items
Keywords attached to a feedback entry

| Column | Type | Notes |
|---|---|---|
| id | INTEGER | PK |
| feedback_id | INTEGER | -> teacher_feedback.None |
| keyword_id | INTEGER | -> feedback_keywords.None |

## feedback_keywords
Predefined keywords (observation / positive)

| Column | Type | Notes |
|---|---|---|
| keyword_id | INTEGER | PK |
| keyword | TEXT |  |
| category | TEXT |  |
| is_active | INTEGER | default 1 |

## grade_scale
Configurable marks-to-grade table

| Column | Type | Notes |
|---|---|---|
| grade | TEXT | PK |
| min_marks | REAL | NOT NULL |
| grade_point | REAL | NOT NULL |
| is_pass | INTEGER | NOT NULL, default 1 |

## ml_models
Model registry (versions, metrics, active flag)

| Column | Type | Notes |
|---|---|---|
| model_id | INTEGER | PK |
| task | TEXT | NOT NULL |
| version | TEXT | NOT NULL |
| algorithm | TEXT | NOT NULL |
| metrics_json | TEXT |  |
| params_json | TEXT |  |
| path | TEXT | NOT NULL |
| n_train | INTEGER |  |
| created_at | TEXT | NOT NULL |
| created_by | TEXT |  |
| is_active | INTEGER | NOT NULL, default 0 |
| notes | TEXT |  |

## ml_predictions
Prediction history

| Column | Type | Notes |
|---|---|---|
| prediction_id | INTEGER | PK |
| student_id | TEXT | NOT NULL |
| subject_id | TEXT |  |
| semester_id | INTEGER |  |
| task | TEXT | NOT NULL |
| prediction | REAL |  |
| label | TEXT |  |
| probabilities_json | TEXT |  |
| model_version | TEXT |  |
| created_at | TEXT | NOT NULL |
| created_by | TEXT |  |

## schema_migrations
Applied migrations

| Column | Type | Notes |
|---|---|---|
| name | TEXT | PK |
| applied_at | TEXT | default CURRENT_TIMESTAMP |

## semester_results
SGPA, CGPA, credits per semester

| Column | Type | Notes |
|---|---|---|
| id | INTEGER | PK |
| student_id | TEXT | -> students.None |
| semester_id | INTEGER | -> semesters.None |
| sgpa | REAL |  |
| cgpa | REAL |  |
| credits_earned | INTEGER |  |

## semesters
Semester names

| Column | Type | Notes |
|---|---|---|
| semester_id | INTEGER | PK |
| semester_name | TEXT |  |

## students
Student master data

| Column | Type | Notes |
|---|---|---|
| student_id | TEXT | PK |
| roll_number | TEXT |  |
| full_name | TEXT |  |
| email | TEXT |  |
| branch | TEXT |  |
| section | TEXT |  |
| admission_year | INTEGER |  |
| is_active | INTEGER | default 1 |
| department | TEXT |  |
| current_semester | INTEGER |  |

## study_plans
Weekly study plans

| Column | Type | Notes |
|---|---|---|
| plan_id | INTEGER | PK |
| student_id | TEXT | NOT NULL, -> students.student_id |
| week_start | TEXT | NOT NULL |
| created_at | TEXT | NOT NULL |
| summary | TEXT |  |

## study_tasks
Plan tasks with completion tracking

| Column | Type | Notes |
|---|---|---|
| task_id | INTEGER | PK |
| plan_id | INTEGER | NOT NULL, -> study_plans.plan_id |
| student_id | TEXT | NOT NULL |
| subject_id | TEXT |  |
| day_of_week | INTEGER | NOT NULL |
| task | TEXT | NOT NULL |
| hours | REAL | NOT NULL |
| is_done | INTEGER | NOT NULL, default 0 |
| completed_at | TEXT |  |

## subject_results
Internal total, final exam (raw /100), total, grade

| Column | Type | Notes |
|---|---|---|
| result_id | INTEGER | PK |
| student_id | TEXT | -> students.None |
| subject_id | TEXT | -> subjects.None |
| semester_id | INTEGER | -> semesters.None |
| internal_total | REAL |  |
| final_exam_marks | REAL |  |
| total_marks | REAL |  |
| grade | TEXT |  |
| grade_point | REAL |  |

## subjects
Subjects per semester with assessment template

| Column | Type | Notes |
|---|---|---|
| subject_id | TEXT | PK |
| subject_code | TEXT |  |
| subject_name | TEXT |  |
| semester_id | INTEGER | -> semesters.semester_id |
| credits | INTEGER |  |
| template_id | TEXT |  |
| category | TEXT | FC / DLES / DC / SPE / PI / OE |
| course_type | TEXT | Theory, Lab, Embedded, Project, ... |
| ltpj | TEXT | lecture-tutorial-practical-project hours |

## teacher_feedback
Permanent feedback entries (fingerprint prevents duplicates)

| Column | Type | Notes |
|---|---|---|
| feedback_id | INTEGER | PK |
| student_id | TEXT | -> students.None |
| teacher_id | TEXT | -> teachers.None |
| subject_id | TEXT | -> subjects.None |
| semester_id | INTEGER | -> semesters.None |
| comment | TEXT |  |
| created_at | TEXT | default CURRENT_TIMESTAMP |
| status | TEXT | default 'visible' |
| fingerprint | TEXT |  |

## teachers
Teacher master data

| Column | Type | Notes |
|---|---|---|
| teacher_id | TEXT | PK |
| full_name | TEXT |  |
| email | TEXT |  |
| department | TEXT |  |
| is_active | INTEGER | default 1 |

## teaching_assignments
Teacher <-> subject <-> section authorisation (drives backend access rules)

| Column | Type | Notes |
|---|---|---|
| assignment_id | INTEGER | PK |
| teacher_id | TEXT | -> teachers.None |
| subject_id | TEXT | -> subjects.None |
| section | TEXT |  |
| academic_year | TEXT |  |

## users
Login accounts (PBKDF2 hash + per-user salt, lockout, must-change flag)

| Column | Type | Notes |
|---|---|---|
| user_id | TEXT | PK |
| username | TEXT |  |
| password_hash | TEXT |  |
| role | TEXT |  |
| student_id | TEXT | -> students.student_id |
| teacher_id | TEXT | -> teachers.teacher_id |
| is_active | INTEGER | default 1 |
| password_salt | TEXT |  |
| password_iterations | INTEGER |  |
| password_changed_at | TEXT |  |
| must_change_password | INTEGER | default 0 |
| failed_attempts | INTEGER | default 0 |
| locked_until | TEXT |  |
| last_login_at | TEXT |  |

## curriculum_categories
Credit limits (minimum required / maximum) per curriculum category

| Column | Type | Notes |
|---|---|---|
| category | TEXT | PK |
| description | TEXT | NOT NULL |
| credits_required | REAL | NOT NULL |
| max_credits | REAL | NOT NULL |
| graded | INTEGER | NOT NULL |
| display_order | INTEGER | NOT NULL |

## curriculum_courses
Course catalogue from the curriculum report with semester placement

| Column | Type | Notes |
|---|---|---|
| course_code | TEXT | PK |
| title | TEXT | NOT NULL |
| category | TEXT | NOT NULL, -> curriculum_categories.category |
| course_type | TEXT | NOT NULL |
| ltpj | TEXT |  |
| credits | REAL | NOT NULL |
| semester_id | INTEGER |  |
| status | TEXT | NOT NULL |
