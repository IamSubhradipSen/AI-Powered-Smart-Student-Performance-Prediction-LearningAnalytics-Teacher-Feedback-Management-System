# AI assistant & agents

## Providers (`src/llm/provider.py`)
`LLM_PROVIDER=auto` picks Anthropic if `ANTHROPIC_API_KEY` is set, otherwise an OpenAI-compatible service if `OPENAI_API_KEY` is set, otherwise **demo mode**.
Keys are read only from environment variables / `.env` (never stored in code or the database). Optional: `LLM_MODEL`, `OPENAI_BASE_URL`.
HTTP uses the standard library only (no extra SDK dependency), with timeouts and error wrapping (`LLMError`).

## RAG
Both assistants retrieve passages from the knowledge base (curriculum, rules, study topics, help, custom documents) and cite them - see `docs/rag.md`.

## Demo mode
A rule-based engine answers from the signed-in user's own data: explain results, weak subjects, revision plan, attendance, forecast, CGPA/SGPA and a
built-in knowledge base of ~20 study topics. Teachers get class summaries, attention lists, risk summaries and draft reports.

## Safety
* Role enforcement: the student assistant only works for students (own data); the teacher assistant for teachers/admins (aggregated data of authorised sections).
* Privacy: contexts contain no names, e-mails, registration numbers or IDs, and no free-text feedback comments (`src/llm/context.py`, tested).
* Validation: question length limit; responses are cleaned, length-capped and rejected if empty.
* Failure handling: any provider error falls back to demo mode with a visible notice - the UI never crashes.
* System prompts forbid inventing numbers, guaranteeing outcomes and recommending official decisions.

## Agents (`src/agents/`)
Academic Analysis, Study Planning, Attendance Monitoring, Teacher Support, Academic Risk Analysis, Report Generation.
* Run through `run_agent`, which validates inputs, checks role, passes a `ToolBox`, and records a run in `agent_runs` and `audit_log` (including denied attempts).
* Tools wrap the authorised services, so data isolation still applies; each tool has an allowed-role set.
* The only write tool is `propose_action` → `agent_proposals` (*pending*). Teachers/admins approve or reject (`decide_proposal`); approval records a decision only.
* Agents never modify marks, grades, attendance, feedback, accounts or disciplinary status (verified by a hash-comparison test of all official tables).
* Optional LLM polishing of wording keeps numbers from the deterministic draft and falls back on failure.
