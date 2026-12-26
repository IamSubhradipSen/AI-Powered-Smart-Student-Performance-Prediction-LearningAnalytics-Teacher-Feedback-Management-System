# Machine-learning methodology

**Synthetic data warning.** Everything here is trained on synthetic demonstration data. Reported metrics measure fit on that data only.

## Tasks
| Task | Unit | Target | Features available at prediction time |
|---|---|---|---|
| `marks` (regression) | student × subject | subject total (/100) | internal marks (tests, quizzes/assignments), subject & semester attendance, previous-semester SGPA/CGPA, earlier average marks, earlier failures and feedback counts, semester, credits, subject code. **Final exam excluded.** |
| `next_sgpa` (regression) | student × semester k | SGPA of semester k+1 | SGPA/CGPA to date, SGPA change, 3-semester mean, variability, attendance, internal %, failures, feedback counts |
| `risk` (classification) | student × semester k | risk class of semester k+1 | same as `next_sgpa` |
| `clusters` (K-Means) | student | - | CGPA, attendance, internal %, SGPA trend slope, SGPA variability, failures, improvement-feedback count |

**Risk definition (configurable in Admin → Semesters & rules):** High if SGPA < 6.0, Moderate if < 7.0, otherwise Low.

## Leakage control
* Previous-semester features are shifted so semester k never sees semester k or later (tested: `tests/test_ml.py`).
* Train/test split and cross-validation are **grouped by student** (`GroupShuffleSplit` 80/20, `GroupKFold(5)`), so no student appears in both sets.
* Selected model = best cross-validated RMSE (regression) / macro-F1 (classification) on the training students; reported metrics come from the held-out students;
  the chosen algorithm is then refit on all rows for deployment.

## Pipeline
Median imputation with missing-value indicators → standard scaling (linear models) → one-hot encoding (subject) → estimator.
Candidates: Linear/Logistic Regression, Decision Tree, Random Forest (balanced class weights for classification).

## Evaluation
Regression: MAE, MSE, RMSE, R² (+ CV RMSE). Classification: accuracy, macro precision/recall/F1, confusion matrix, one-vs-rest ROC-AUC.
Clustering: silhouette score for k = 3, 4, 5 (best k kept); clusters are named in plain language from their centres.
View all numbers in **Admin → ML models**.

## Explainability
SHAP (`TreeExplainer` for forests/trees, `LinearExplainer` for linear models). Contributions of one-hot and missing-indicator columns are summed back to the
original feature. If SHAP cannot run, an occlusion/permutation method is used and labelled as such.

## Persistence, versioning, history
Models are saved with Joblib in `models/`, registered in `ml_models` (task, version, algorithm, metrics, active flag). Retraining creates new versions;
older ones can be re-activated. Individual predictions are stored in `ml_predictions` (one per student/task/day/model).

## Limitations
Small synthetic cohort (100 students); strong student-level effects; risk thresholds are illustrative; models were not validated on any real institution.
Predictions are estimates - never guarantees - and must not be used for automatic decisions, labels or penalties.
