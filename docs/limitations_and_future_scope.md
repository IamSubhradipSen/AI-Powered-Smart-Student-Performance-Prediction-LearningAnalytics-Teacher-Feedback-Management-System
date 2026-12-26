# Limitations and future scope

## Limitations
* Synthetic data only; metrics are not evidence of real-world accuracy.
* SQLite and a single Streamlit process suit demos and small deployments, not high concurrency.
* The demo timeline is idealised: students admitted in 2024 have eight semesters of results.
* Grade thresholds, risk thresholds and attendance rules are illustrative defaults, not institutional policy (all editable).
* Demo mode of the assistant is rule-based; it is helpful but not a language model.
* No e-mail/SMS notifications and no single-sign-on.

## Future scope
Neural embeddings and a vector database for RAG (the current retriever is lexical TF-IDF); PDF ingestion for the knowledge base; PostgreSQL and an API layer; SSO and two-factor authentication; real-data onboarding with consent and privacy review; fairness analysis of the models;
scheduled retraining and monitoring; parent/advisor portals; notifications; timetable and assignment integration.
