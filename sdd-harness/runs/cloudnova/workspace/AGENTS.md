# AGENTS.md

Short rules for later agents. Closest file wins. If I contradict this in chat, follow chat, then write the decision into `specs/constitution.md`.

- problem_id: `cloudnova-track-b`
- Specs I approved: `specs/`
- Briefing: `uploads/BUSINESS_CONTEXT (1).md` (repo root)
- Ledger: `uploads/cloudnova_invoices (1).csv`
- Don't paste the CSV. Schema + a few dirty rows live in `specs/samples.md` if present.
- Don't rewrite the locked CloudNova goldens.
- Don't start implementation unless `review.json` is yes (this workspace already is).
- Longer notes: `sdd-harness/agent/instructions.md`.
- Spec before code. Path, not dump. SQL for totals, not RAG.
- Bad input: typed error, `answer=null`, `query=null`. Never a fake number.
- Binary evals; grade number and SQL; don't edit expected answers to hide a bug.
