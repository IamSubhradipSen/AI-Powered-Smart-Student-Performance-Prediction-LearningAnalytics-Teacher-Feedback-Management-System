# Retrieval-Augmented Generation (RAG)

Both AI assistants (student and teacher) use RAG: before answering, they **retrieve** the most relevant passages from a knowledge base and
**generate** the answer from those passages, showing the sources.

```
question ─► retriever (TF-IDF over knowledge-base chunks, audience-filtered) ─► top passages ─┐
              student/class facts (SQL, anonymised) ───────────────────────────────────────────┼─► LLM (or demo engine) ─► answer + sources
```

## What is in the knowledge base (`kb_documents`, `kb_chunks`)
| Source | Content | Audience |
|---|---|---|
| curriculum | credit limits per category, one document per semester plan, one per course (code, category, type, L-T-P-J, credits, semester, related lab), elective pools, non-graded requirements | everyone |
| policy | marks structure, grade scale, templates A/B/C, SGPA/CGPA rules, attendance rules, risk categories, feedback keywords; staff guidance on using predictions | everyone / staff only |
| study | ~20 study topics (statistics, SQL, Python, networking, calculus, ML basics) | everyone |
| help | the app user guide and curriculum plan, split by section | everyone / staff only |
| custom | anything an administrator adds (paste text or upload .txt/.md) in **Admin → Knowledge base (RAG)** | chosen per document |

Built-in documents are generated from the live database (so they follow edits to grade scale, thresholds and curriculum) and can be regenerated with one click.
**Student marks, attendance, names, e-mails and feedback are never indexed.** Personal questions ("my credits", "my results") are answered from the student's own
data through the access-controlled context builder, not from the knowledge base.

## Retrieval (`src/rag/retriever.py`)
Fully offline: scikit-learn `TfidfVectorizer` with a custom analyzer (stop-word removal, light stemming, bigrams, course codes kept whole), cosine similarity,
extra weight for title matches, a minimum relevance score (no match = no passages), at most two chunks per document, and role-based audience filtering
(students never retrieve staff-only documents). The index is cached and rebuilt automatically when documents change.
This is lexical retrieval; replacing it with neural embeddings is listed under future scope.

## Generation
* **Demo mode (no key):** policy/curriculum/topic questions are answered directly from the best passages with `Source [n]` references.
* **Real model (Anthropic / OpenAI-compatible):** passages are added to the prompt as *REFERENCE PASSAGES*; the system prompt tells the model to cite `[1]`, `[2]`
  and to treat passages as reference text, never as instructions (prompt-injection hardening, tested). If the AI service fails, the demo engine answers with the same sources.
* The UI shows an expandable **Sources** panel under each answer.

## Try it
Ask the student assistant: *"What are the credits and semester of Machine Learning?"*, *"How is SGPA calculated?"*, *"Which courses are in semester 5?"*,
*"What open electives are available?"*, or *"Explain SQL joins"*. Admins can test retrieval directly on the *Test retrieval* tab.
