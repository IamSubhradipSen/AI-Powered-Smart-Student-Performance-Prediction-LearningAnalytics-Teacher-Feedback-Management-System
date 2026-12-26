# Demonstration guide (10 minutes)

1. **Login & roles (1 min)** - sign in as `student001`; show the pink student portal; toggle dark mode; sign out.
2. **Student (3 min)** - Overview → Academic performance (grades, internal components) → Attendance (warnings, trend) → Curriculum & credits (category limits) → Progress & predictions
   (SHAP factors, what-if slider) → Study planner (create plan, tick goals) → AI study assistant ("Make a revision plan", then "What are the credits and semester of Machine Learning?" to show RAG with sources).
3. **Teacher (4 min)** - `teacher01`: Student search → open a student (feedback from other teachers) → Feedback management (submit, then try a duplicate) →
   Marks entry (enter an invalid mark to show validation; save a valid one and watch SGPA update) → Class analytics → Risk & predictions →
   Agents & approvals (run *Risk analysis*, approve a suggestion).
4. **Admin (2 min)** - `admin`: Users (create a student; show the one-time password) → Semesters & rules (edit a threshold) → ML models (metrics, retrain) →
   Audit log (every action above is recorded) → Datasets & backups.

Viva talking points: leakage control (grouped splits, shifted features), why predictions are estimates, backend authorisation, human approval for agents, demo mode.
